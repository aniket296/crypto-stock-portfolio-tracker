"""Unit tests for anonymous CoinGecko/Yahoo quote fetcher, offline cache, and local alert engine."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from decimal import Decimal

import pytest

from src.core.alert_engine import LocalAlertEngine
from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.core.price_fetcher import AnonymousQuoteFetcher
from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    AssetClass,
    QuoteSnapshot,
    Transaction,
    TxType,
)


class _FakeHTTPResponse:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def test_coingecko_and_yahoo_parsing(
    monkeypatch: pytest.MonkeyPatch,
    portfolio_db: PortfolioDatabase,
    quote_fetcher: AnonymousQuoteFetcher,
) -> None:
    """Verify CoinGecko crypto bulk fetch and Yahoo Finance equity chart parsing."""
    requested_urls: list[str] = []

    def fake_urlopen(req: urllib.request.Request, timeout: int = 8) -> _FakeHTTPResponse:
        requested_urls.append(req.full_url)
        if "coingecko.com" in req.full_url:
            return _FakeHTTPResponse(
                {
                    "bitcoin": {"usd": 92500.75, "usd_24h_change": 4.12},
                    "solana": {"usd": 188.40, "usd_24h_change": -2.35},
                }
            )
        if "query1.finance.yahoo.com" in req.full_url:
            return _FakeHTTPResponse(
                {
                    "chart": {
                        "result": [
                            {
                                "meta": {
                                    "regularMarketPrice": 240.00,
                                    "chartPreviousClose": 200.00,
                                }
                            }
                        ]
                    }
                }
            )
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = quote_fetcher.fetch_quotes(
        {
            "BTC": AssetClass.CRYPTO,
            "SOL": AssetClass.CRYPTO,
            "AAPL": AssetClass.STOCK,
            "USDC": AssetClass.STABLECOIN,
        },
        offline_mode=False,
    )

    assert result["offline"] is False
    assert result["updated"] == 4
    assert result["cached_used"] == 0
    assert result["errors"] == []
    assert len(requested_urls) == 2  # 1 bulk CoinGecko + 1 Yahoo

    btc = portfolio_db.get_quote("BTC")
    assert btc is not None and btc.price == Decimal("92500.75") and btc.source == "coingecko"

    aapl = portfolio_db.get_quote("AAPL")
    assert aapl is not None and aapl.price == Decimal("240.0") and aapl.change_24h_pct == Decimal("20.00")

    usdc = portfolio_db.get_quote("USDC")
    assert usdc is not None and usdc.price == Decimal("1.00")


def test_offline_mode_blocks_all_network_calls(
    monkeypatch: pytest.MonkeyPatch,
    quote_fetcher: AnonymousQuoteFetcher,
) -> None:
    """In Offline Cache Mode, zero outbound HTTP requests may be issued."""
    def fail_if_called(*args: object, **kwargs: object) -> None:
        raise AssertionError("Network call attempted while offline_mode=True!")

    monkeypatch.setattr(urllib.request, "urlopen", fail_if_called)

    result = quote_fetcher.fetch_quotes(
        {"BTC": AssetClass.CRYPTO, "NVDA": AssetClass.STOCK},
        offline_mode=True,
    )
    assert result["offline"] is True
    assert result["updated"] == 0
    assert result["cached_used"] == 2
    assert result["errors"] == []


def test_network_error_preserves_cached_quotes(
    monkeypatch: pytest.MonkeyPatch,
    portfolio_db: PortfolioDatabase,
    quote_fetcher: AnonymousQuoteFetcher,
) -> None:
    """On upstream HTTP/network failure, previously cached SQLite quotes remain intact."""
    portfolio_db.upsert_quote(
        QuoteSnapshot("BTC", AssetClass.CRYPTO, Decimal("88000.00"), Decimal("1.50"), "cache")
    )

    def raise_network_error(*args: object, **kwargs: object) -> None:
        raise urllib.error.URLError("DNS timeout")

    monkeypatch.setattr(urllib.request, "urlopen", raise_network_error)

    result = quote_fetcher.fetch_quotes({"BTC": AssetClass.CRYPTO}, offline_mode=False)
    assert result["updated"] == 0
    assert result["cached_used"] == 1
    assert len(result["errors"]) == 1

    cached = portfolio_db.get_quote("BTC")
    assert cached is not None and cached.price == Decimal("88000.00")


def test_manual_quote_override_and_local_alert_engine(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
    quote_fetcher: AnonymousQuoteFetcher,
    alert_engine: LocalAlertEngine,
) -> None:
    """Verify manual quote overrides and PRICE_ABOVE / PRICE_BELOW / ALLOCATION_OVER_PCT alerts."""
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2025-01-01", "BTC", AssetClass.CRYPTO, TxType.BUY, Decimal("1"), Decimal("70000"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2025-01-01", "AAPL", AssetClass.STOCK, TxType.BUY, Decimal("10"), Decimal("200"))
    )

    quote_fetcher.set_manual_quote("BTC", AssetClass.CRYPTO, Decimal("98000.00"), Decimal("4.50"))
    quote_fetcher.set_manual_quote("AAPL", AssetClass.STOCK, Decimal("190.00"), Decimal("-1.20"))

    summary = portfolio_engine.compute_portfolio()
    rules = [
        AlertRule(1, "BTC", AlertCondition.PRICE_ABOVE, Decimal("95000"), True, "Take profit"),
        AlertRule(2, "AAPL", AlertCondition.PRICE_BELOW, Decimal("195"), True, "Buy dip"),
        AlertRule(3, "BTC", AlertCondition.ALLOCATION_OVER_PCT, Decimal("80"), True, "Rebalance"),
        AlertRule(4, "BTC", AlertCondition.PRICE_ABOVE, Decimal("1000"), False, "Disabled rule"),
    ]
    triggered = alert_engine.evaluate_alerts(rules, portfolio_db.list_quotes(), summary)
    assert len(triggered) == 3
    triggered_ids = {t.rule.rule_id for t in triggered}
    assert triggered_ids == {1, 2, 3}
