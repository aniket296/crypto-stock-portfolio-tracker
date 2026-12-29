"""Deep-coverage backend edge-case tests for FIFO accounting, privacy quote fetcher, alerts, and exports."""

from __future__ import annotations

import csv
import json
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from src.core.alert_engine import LocalAlertEngine
from src.core.demo_seeder import seed_demo_portfolio
from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.core.price_fetcher import AnonymousQuoteFetcher
from src.core.report_exporter import (
    export_holdings_csv,
    export_portfolio_json,
    export_realized_gains_csv,
    import_trades_csv,
)
from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    AssetClass,
    QuoteSnapshot,
    Transaction,
    TxType,
)


class _MockResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_MockResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


# ----------------------------------------------------------------------
# 1.1 Exact Decimal FIFO Accounting, Fee Handling & Oversell Guard
# ----------------------------------------------------------------------
def test_three_lot_fifo_partial_and_full_consumption_with_fees(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Verify 3-lot BTC FIFO partial + full lot consumption with proportional buy and sell fees."""
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2026-01-10",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("0.50000000"),
            unit_price=Decimal("40000.00"),
            fee=Decimal("20.00"),
            notes="Lot 1",
        )
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2026-02-10",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("0.50000000"),
            unit_price=Decimal("60000.00"),
            fee=Decimal("30.00"),
            notes="Lot 2",
        )
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2026-03-10",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("0.25000000"),
            unit_price=Decimal("80000.00"),
            fee=Decimal("10.00"),
            notes="Lot 3",
        )
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2026-04-10",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.SELL,
            quantity=Decimal("0.75000000"),
            unit_price=Decimal("90000.00"),
            fee=Decimal("45.00"),
            notes="Partial FIFO liquidation",
        )
    )

    portfolio_db.upsert_quote(
        QuoteSnapshot("BTC", AssetClass.CRYPTO, Decimal("95000.00"), Decimal("2.50"), "coingecko")
    )
    summary = portfolio_engine.compute_portfolio()

    # Expect 2 realized slices: 0.50 from Lot 1 and 0.25 from Lot 2
    assert len(summary.realized_sales) == 2
    s1, s2 = summary.realized_sales

    assert s1.buy_date == "2026-01-10"
    assert s1.quantity_sold == Decimal("0.50000000")
    assert s1.total_cost_basis == Decimal("20020.00")
    assert s1.total_proceeds == Decimal("44970.00")
    assert s1.realized_pnl == Decimal("24950.00")

    assert s2.buy_date == "2026-02-10"
    assert s2.quantity_sold == Decimal("0.25000000")
    assert s2.total_cost_basis == Decimal("15015.00")
    assert s2.total_proceeds == Decimal("22485.00")
    assert s2.realized_pnl == Decimal("7470.00")

    assert summary.total_realized_pnl == Decimal("32420.00")

    # Remaining open position: 0.25 from Lot 2 ($15,015) + 0.25 from Lot 3 ($20,010) = $35,025
    assert len(summary.holdings) == 1
    btc = summary.holdings[0]
    assert btc.quantity == Decimal("0.50000000")
    assert btc.total_cost_basis == Decimal("35025.00")
    assert btc.market_value == Decimal("47500.00")
    assert btc.unrealized_pnl == Decimal("12475.00")


def test_oversell_by_one_satoshi_and_predated_sell_rejected(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Overselling by 0.00000001 units or selling before any BUY must fail cleanly with zero corrupt rows."""
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2026-02-01",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("1.00000000"),
            unit_price=Decimal("80000.00"),
        )
    )

    # Oversell by 1 satoshi (0.00000001 BTC)
    with pytest.raises(ValueError, match="Insufficient BTC balance"):
        portfolio_engine.validate_and_record_tx(
            Transaction(
                tx_id=None,
                tx_date="2026-02-05",
                ticker="BTC",
                asset_class=AssetClass.CRYPTO,
                tx_type=TxType.SELL,
                quantity=Decimal("1.00000001"),
                unit_price=Decimal("85000.00"),
            )
        )

    # Transfer out exceeding open quantity
    with pytest.raises(ValueError, match="Insufficient BTC balance"):
        portfolio_engine.validate_and_record_tx(
            Transaction(
                tx_id=None,
                tx_date="2026-02-06",
                ticker="BTC",
                asset_class=AssetClass.CRYPTO,
                tx_type=TxType.TRANSFER_OUT,
                quantity=Decimal("1.00000001"),
                unit_price=Decimal("0.00"),
            )
        )

    # Sell dated prior to any BUY
    with pytest.raises(ValueError, match="Insufficient BTC balance"):
        portfolio_engine.validate_and_record_tx(
            Transaction(
                tx_id=None,
                tx_date="2026-01-15",
                ticker="BTC",
                asset_class=AssetClass.CRYPTO,
                tx_type=TxType.SELL,
                quantity=Decimal("0.10000000"),
                unit_price=Decimal("75000.00"),
            )
        )

    # Confirm zero corrupt rows persisted
    assert len(portfolio_db.list_transactions()) == 1


def test_dividends_staking_and_transfer_out_mechanics(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Verify DIVIDEND leaves share count unchanged, STAKING adds income + units, TRANSFER_OUT relieves lots without P&L."""
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-01-01", "VOO", AssetClass.ETF, TxType.BUY, Decimal("10"), Decimal("500.00"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-01-15", "VOO", AssetClass.ETF, TxType.DIVIDEND, Decimal("10"), Decimal("1.75"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-01-10", "SOL", AssetClass.CRYPTO, TxType.BUY, Decimal("20"), Decimal("150.00"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-02-01", "SOL", AssetClass.CRYPTO, TxType.STAKING, Decimal("1.25"), Decimal("180.00"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-02-15", "SOL", AssetClass.CRYPTO, TxType.TRANSFER_OUT, Decimal("5"), Decimal("0.00"))
    )

    portfolio_db.upsert_quote(QuoteSnapshot("VOO", AssetClass.ETF, Decimal("510.00"), Decimal("0.5"), "yahoo"))
    portfolio_db.upsert_quote(QuoteSnapshot("SOL", AssetClass.CRYPTO, Decimal("200.00"), Decimal("3.0"), "coingecko"))

    summary = portfolio_engine.compute_portfolio()
    voo = next(h for h in summary.holdings if h.ticker == "VOO")
    sol = next(h for h in summary.holdings if h.ticker == "SOL")

    assert voo.quantity == Decimal("10.00000000")
    assert voo.income_earned == Decimal("17.50")

    # 20 bought + 1.25 staked - 5 transferred out = 16.25 SOL
    assert sol.quantity == Decimal("16.25000000")
    assert sol.income_earned == Decimal("225.00")
    assert summary.total_realized_pnl == Decimal("0.00")
    assert len(summary.realized_sales) == 0


def test_out_of_order_backdated_buy_replays_chronologically(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Inserting a backdated BUY after a SELL must replay in (tx_date, tx_id) order for FIFO."""
    # Initial BUY on Feb 1 @ $200, SELL on Mar 1 @ $300
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-02-01", "AAPL", AssetClass.STOCK, TxType.BUY, Decimal("10"), Decimal("200.00"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-03-01", "AAPL", AssetClass.STOCK, TxType.SELL, Decimal("5"), Decimal("300.00"))
    )
    # Backdated BUY inserted later with Jan 1 date @ $100
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-01-01", "AAPL", AssetClass.STOCK, TxType.BUY, Decimal("5"), Decimal("100.00"))
    )

    summary = portfolio_engine.compute_portfolio()
    # FIFO must consume the Jan 1 lot ($100 cost) first -> realized gain = 5 * ($300 - $100) = $1,000
    assert len(summary.realized_sales) == 1
    assert summary.realized_sales[0].buy_date == "2026-01-01"
    assert summary.realized_sales[0].realized_pnl == Decimal("1000.00")
    assert summary.holdings[0].quantity == Decimal("10.00000000")
    assert summary.holdings[0].total_cost_basis == Decimal("2000.00")


# ----------------------------------------------------------------------
# 1.2 Privacy-Hardened Quote Fetcher, Offline Cache & Local Alert Engine
# ----------------------------------------------------------------------
def test_privacy_payload_audit_and_optional_api_key_header(
    monkeypatch: pytest.MonkeyPatch,
    portfolio_db: PortfolioDatabase,
) -> None:
    """Verify outbound requests leak zero portfolio details and only attach CoinGecko key when set."""
    captured: list[tuple[str, dict[str, str]]] = []

    def fake_urlopen(req: urllib.request.Request, timeout: int = 8) -> _MockResponse:
        headers = {k.lower(): v for k, v in req.header_items()}
        captured.append((req.full_url, headers))
        if "coingecko.com" in req.full_url:
            return _MockResponse(
                {
                    "bitcoin": {"usd": 91000.0, "usd_24h_change": 2.1},
                    "ethereum": {"usd": 3300.0, "usd_24h_change": -0.8},
                }
            )
        if "yahoo.com" in req.full_url:
            return _MockResponse(
                {
                    "chart": {
                        "result": [
                            {"meta": {"regularMarketPrice": 215.5, "chartPreviousClose": 210.0}}
                        ]
                    }
                }
            )
        raise AssertionError(f"Unexpected host: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    # Without API key
    fetcher_no_key = AnonymousQuoteFetcher(portfolio_db, timeout_sec=5, coingecko_api_key="")
    res1 = fetcher_no_key.fetch_quotes(
        {
            "BTC": AssetClass.CRYPTO,
            "ETH": AssetClass.CRYPTO,
            "AAPL": AssetClass.STOCK,
            "VOO": AssetClass.ETF,
        }
    )
    assert res1["updated"] == 4
    cg_req_no_key = next(h for u, h in captured if "coingecko" in u)
    assert "x-cg-demo-api-key" not in cg_req_no_key

    # Ensure zero private metadata ever appears in URLs or headers
    for url, hdrs in captured:
        combined = url.lower() + " " + json.dumps(hdrs).lower()
        assert "quantity" not in combined
        assert "wallet" not in combined
        assert "balance" not in combined

    # With API key configured
    captured.clear()
    fetcher_with_key = AnonymousQuoteFetcher(portfolio_db, timeout_sec=5, coingecko_api_key="CG-DEMO-TEST-KEY")
    res2 = fetcher_with_key.fetch_quotes({"BTC": AssetClass.CRYPTO})
    assert res2["updated"] == 1
    cg_req_with_key = next(h for u, h in captured if "coingecko" in u)
    assert cg_req_with_key.get("x-cg-demo-api-key") == "CG-DEMO-TEST-KEY"


def test_strict_offline_cache_isolation(
    monkeypatch: pytest.MonkeyPatch,
    portfolio_db: PortfolioDatabase,
    quote_fetcher: AnonymousQuoteFetcher,
) -> None:
    """Offline mode must guarantee zero outbound HTTP calls while preserving cached SQLite quotes."""
    portfolio_db.upsert_quote(
        QuoteSnapshot("BTC", AssetClass.CRYPTO, Decimal("85000.00"), Decimal("1.00"), "cache")
    )

    def fail_on_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Network call attempted in offline mode")

    monkeypatch.setattr(urllib.request, "urlopen", fail_on_network)

    res = quote_fetcher.fetch_quotes(
        {"BTC": AssetClass.CRYPTO, "AAPL": AssetClass.STOCK},
        offline_mode=True,
    )
    assert res["offline"] is True
    assert res["updated"] == 0
    assert res["cached_used"] == 2
    assert portfolio_db.get_quote("BTC").price == Decimal("85000.00")


def test_http_429_and_timeout_preserve_cached_quotes(
    monkeypatch: pytest.MonkeyPatch,
    portfolio_db: PortfolioDatabase,
    quote_fetcher: AnonymousQuoteFetcher,
) -> None:
    """CoinGecko HTTP 429 and Yahoo TimeoutError must keep cached quotes intact and return warnings."""
    portfolio_db.upsert_quote(
        QuoteSnapshot("BTC", AssetClass.CRYPTO, Decimal("85000.00"), Decimal("1.20"), "cache")
    )
    portfolio_db.upsert_quote(
        QuoteSnapshot("AAPL", AssetClass.STOCK, Decimal("220.00"), Decimal("0.50"), "cache")
    )

    def fail_upstream(req: urllib.request.Request, timeout: int = 8) -> None:
        if "coingecko" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", hdrs=None, fp=None)  # type: ignore[arg-type]
        raise TimeoutError("Read timed out")

    monkeypatch.setattr(urllib.request, "urlopen", fail_upstream)

    res = quote_fetcher.fetch_quotes(
        {"BTC": AssetClass.CRYPTO, "AAPL": AssetClass.STOCK},
        offline_mode=False,
    )
    assert res["updated"] == 0
    assert res["cached_used"] == 2
    assert len(res["errors"]) == 2
    assert any("429" in e for e in res["errors"])
    assert any("AAPL" in e for e in res["errors"])
    assert portfolio_db.get_quote("BTC").price == Decimal("85000.00")
    assert portfolio_db.get_quote("AAPL").price == Decimal("220.00")


def test_manual_quote_and_alert_engine_enabled_vs_disabled(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
    quote_fetcher: AnonymousQuoteFetcher,
    alert_engine: LocalAlertEngine,
) -> None:
    """Verify set_manual_quote() and LocalAlertEngine evaluation across enabled and disabled rules."""
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-01-01", "BTC", AssetClass.CRYPTO, TxType.BUY, Decimal("1"), Decimal("70000"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2026-01-01", "NVDA", AssetClass.STOCK, TxType.BUY, Decimal("20"), Decimal("120"))
    )

    q_btc = quote_fetcher.set_manual_quote("BTC", AssetClass.CRYPTO, Decimal("96000.00"), Decimal("3.20"))
    q_nvda = quote_fetcher.set_manual_quote("NVDA", AssetClass.STOCK, Decimal("115.00"), Decimal("-2.10"))
    assert q_btc.source == "manual" and q_nvda.source == "manual"

    summary = portfolio_engine.compute_portfolio()
    r1 = portfolio_db.create_alert_rule(
        AlertRule(None, "BTC", AlertCondition.PRICE_ABOVE, Decimal("95000"), True, "Trim")
    )
    r2 = portfolio_db.create_alert_rule(
        AlertRule(None, "NVDA", AlertCondition.PRICE_BELOW, Decimal("120"), True, "Accumulate")
    )
    r3 = portfolio_db.create_alert_rule(
        AlertRule(None, "BTC", AlertCondition.ALLOCATION_OVER_PCT, Decimal("90"), True, "Concentration")
    )
    r4 = portfolio_db.create_alert_rule(
        AlertRule(None, "BTC", AlertCondition.PRICE_ABOVE, Decimal("1000"), False, "Disabled")
    )

    triggered = alert_engine.evaluate_alerts(
        portfolio_db.list_alert_rules(),
        portfolio_db.list_quotes(),
        summary,
    )
    assert {t.rule.rule_id for t in triggered} == {r1.rule_id, r2.rule_id, r3.rule_id}
    assert r4.rule_id not in {t.rule.rule_id for t in triggered}


# ----------------------------------------------------------------------
# 1.3 Messy Trade CSV Importer & Export Round-Trip
# ----------------------------------------------------------------------
def test_messy_csv_import_and_full_export_round_trip(
    tmp_path: Path,
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Verify messy currency/blank-row CSV import and Holdings/FIFO/JSON export round-trip."""
    messy_csv = tmp_path / "messy_trades.csv"
    messy_csv.write_text(
        "Date,Ticker,Asset_Class,Side,Quantity,Price,Fee,Notes\n"
        "\n"
        "2026-01-10,ETH,Crypto,BUY,0.00250000,\"$1,250.50\",$0.25,Micro DCA\n"
        "   ,   ,   ,   ,   ,   ,   ,   \n"
        "2026-01-12,ETH,Crypto,SELL,0.50000000,\"$1,300.00\",$0.50,Oversell should skip\n",
        encoding="utf-8",
    )
    imp = import_trades_csv(messy_csv, portfolio_engine)
    assert imp["imported_count"] == 1
    assert imp["skipped_rows"] == 1
    assert "Insufficient ETH balance" in imp["errors"][0]

    # Seed demo portfolio and test full export round-trip
    seed_demo_portfolio(portfolio_db, portfolio_engine)
    summary = portfolio_engine.compute_portfolio()
    txs = portfolio_db.list_transactions()

    h_csv = tmp_path / "holdings.csv"
    f_csv = tmp_path / "fifo_gains.csv"
    p_json = tmp_path / "portfolio.json"

    export_holdings_csv(summary, h_csv)
    export_realized_gains_csv(summary.realized_sales, f_csv)
    export_portfolio_json(summary, txs, p_json)

    with h_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        h_rows = list(csv.DictReader(fh))
    assert len(h_rows) == len(summary.holdings)
    assert set(h_rows[0].keys()) == {
        "Ticker",
        "Asset_Class",
        "Quantity",
        "Avg_Cost_USD",
        "Current_Price_USD",
        "Market_Value_USD",
        "Unrealized_PnL_USD",
        "Unrealized_PnL_Pct",
        "Realized_PnL_USD",
        "Income_USD",
        "Allocation_Pct",
        "Quote_Source",
    }

    with f_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        f_rows = list(csv.DictReader(fh))
    assert len(f_rows) == len(summary.realized_sales) > 0
    for row in f_rows:
        assert Decimal(row["Realized_PnL"]) == Decimal(row["Total_Proceeds"]) - Decimal(row["Total_Cost_Basis"])

    parsed_json = json.loads(p_json.read_text(encoding="utf-8"))
    assert Decimal(parsed_json["summary"]["total_market_value"]) == summary.total_market_value
    assert len(parsed_json["transactions"]) == len(txs)
