"""Privacy-hardened dual-source anonymous quote fetcher with local SQLite cache & offline mode.

Sends strictly ticker-only public GET requests (zero wallet addresses, zero exchange keys,
and zero position quantities). All fetched quotes are cached locally in SQLite so the app
works seamlessly in air-gapped Offline Cache Mode or during upstream API rate limits.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from src.core.portfolio_db import PortfolioDatabase
from src.models.portfolio_models import AssetClass, QuoteSnapshot
from src.utils.config import quantize_usd
from src.utils.logger import get_logger

logger = get_logger("price_fetcher")

COINGECKO_SIMPLE_PRICE_URL = "https://api.coingecko.com/api/v3/simple/price"
YAHOO_CHART_URL_TEMPLATE = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=2d"

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

COINGECKO_SYMBOL_MAP: dict[str, str] = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "ADA": "cardano",
    "XRP": "ripple",
    "DOGE": "dogecoin",
    "AVAX": "avalanche-2",
    "DOT": "polkadot",
    "LINK": "chainlink",
    "MATIC": "matic-network",
    "POL": "polygon-ecosystem-token",
    "LTC": "litecoin",
    "ATOM": "cosmos",
    "UNI": "uniswap",
    "USDC": "usd-coin",
    "USDT": "tether",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_decimal(raw: Any, default: Decimal = Decimal("0.00")) -> Decimal:
    if raw is None:
        return default
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return default


class AnonymousQuoteFetcher:
    """Fetches anonymous ticker-only quotes from CoinGecko and Yahoo Finance with SQLite caching."""

    def __init__(
        self,
        db: PortfolioDatabase,
        timeout_sec: int = 8,
        coingecko_api_key: str = "",
    ) -> None:
        self.db = db
        self.timeout_sec = max(2, int(timeout_sec))
        self.coingecko_api_key = coingecko_api_key.strip()

    def set_manual_quote(
        self,
        ticker: str,
        asset_class: AssetClass,
        price: Decimal,
        change_24h_pct: Decimal = Decimal("0.00"),
    ) -> QuoteSnapshot:
        """Persist a user-supplied manual price override into SQLite quotes_cache."""
        clean_ticker = ticker.strip().upper()
        if not clean_ticker:
            raise ValueError("Ticker cannot be empty.")
        if price < Decimal("0"):
            raise ValueError("Manual price cannot be negative.")
        snap = QuoteSnapshot(
            ticker=clean_ticker,
            asset_class=asset_class,
            price=price,
            change_24h_pct=quantize_usd(change_24h_pct),
            source="manual",
            updated_at=_utc_now_iso(),
        )
        return self.db.upsert_quote(snap)

    def fetch_quotes(
        self,
        tickers_by_class: dict[str, AssetClass],
        offline_mode: bool = False,
    ) -> dict[str, Any]:
        """Fetch quotes for all provided tickers or return cached-only status in offline mode."""
        normalized: dict[str, AssetClass] = {
            k.strip().upper(): v for k, v in tickers_by_class.items() if k.strip()
        }

        if offline_mode:
            logger.info(
                "Offline Cache Mode active: blocked outbound HTTP calls for %d tickers.",
                len(normalized),
            )
            return {
                "updated": 0,
                "cached_used": len(normalized),
                "errors": [],
                "offline": True,
            }

        updated = 0
        cached_used = 0
        errors: list[str] = []

        crypto_tickers: list[str] = []
        equity_tickers: list[tuple[str, AssetClass]] = []

        for ticker, asset_class in normalized.items():
            if asset_class in (AssetClass.STABLECOIN, AssetClass.CASH) or ticker in {
                "USDC",
                "USDT",
                "USD",
            }:
                self.db.upsert_quote(
                    QuoteSnapshot(
                        ticker=ticker,
                        asset_class=asset_class,
                        price=Decimal("1.00"),
                        change_24h_pct=Decimal("0.00"),
                        source="stable_peg",
                        updated_at=_utc_now_iso(),
                    )
                )
                updated += 1
            elif asset_class == AssetClass.CRYPTO:
                crypto_tickers.append(ticker)
            else:
                equity_tickers.append((ticker, asset_class))

        # 1. Bulk CoinGecko request for all crypto tickers
        if crypto_tickers:
            cg_updated, cg_cached, cg_errors = self._fetch_coingecko_bulk(crypto_tickers)
            updated += cg_updated
            cached_used += cg_cached
            errors.extend(cg_errors)

        # 2. Anonymous ticker-only Yahoo Finance chart requests for stocks & ETFs
        for ticker, asset_class in equity_tickers:
            ok, err = self._fetch_yahoo_single(ticker, asset_class)
            if ok:
                updated += 1
            else:
                cached_used += 1
                if err:
                    errors.append(err)

        logger.info(
            "Quote refresh finished: updated=%d, cached_fallback=%d, warnings=%d",
            updated,
            cached_used,
            len(errors),
        )
        return {
            "updated": updated,
            "cached_used": cached_used,
            "errors": errors,
            "offline": False,
        }

    def _fetch_coingecko_bulk(
        self, tickers: list[str]
    ) -> tuple[int, int, list[str]]:
        """Fetch crypto prices in a single anonymous CoinGecko simple/price request."""
        updated = 0
        cached_used = 0
        errors: list[str] = []

        id_to_tickers: dict[str, list[str]] = {}
        for ticker in tickers:
            cg_id = COINGECKO_SYMBOL_MAP.get(ticker, ticker.lower())
            id_to_tickers.setdefault(cg_id, []).append(ticker)

        ids_param = ",".join(sorted(id_to_tickers.keys()))
        query = urllib.parse.urlencode(
            {
                "ids": ids_param,
                "vs_currencies": "usd",
                "include_24hr_change": "true",
            }
        )
        url = f"{COINGECKO_SIMPLE_PRICE_URL}?{query}"
        headers = {
            "Accept": "application/json",
            "User-Agent": BROWSER_USER_AGENT,
        }
        if self.coingecko_api_key:
            headers["x-cg-demo-api-key"] = self.coingecko_api_key

        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw_body = resp.read().decode("utf-8")
            payload = json.loads(raw_body)
            if not isinstance(payload, dict):
                raise ValueError("Unexpected CoinGecko JSON structure.")
        except urllib.error.HTTPError as exc:
            msg = f"CoinGecko HTTP {exc.code}: kept cached crypto quotes."
            logger.warning(msg)
            return 0, len(tickers), [msg]
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            msg = f"CoinGecko unavailable ({exc}): kept cached crypto quotes."
            logger.warning(msg)
            return 0, len(tickers), [msg]

        now_iso = _utc_now_iso()
        for cg_id, mapped_tickers in id_to_tickers.items():
            entry = payload.get(cg_id)
            if not isinstance(entry, dict) or "usd" not in entry:
                for t in mapped_tickers:
                    cached_used += 1
                    errors.append(f"CoinGecko missing quote for {t} (id={cg_id}); using cache.")
                continue

            price = _safe_decimal(entry.get("usd"), default=Decimal("-1"))
            if price < Decimal("0"):
                for t in mapped_tickers:
                    cached_used += 1
                    errors.append(f"CoinGecko invalid price for {t}; using cache.")
                continue

            change_24h = quantize_usd(_safe_decimal(entry.get("usd_24h_change"), Decimal("0.00")))
            for t in mapped_tickers:
                self.db.upsert_quote(
                    QuoteSnapshot(
                        ticker=t,
                        asset_class=AssetClass.CRYPTO,
                        price=price,
                        change_24h_pct=change_24h,
                        source="coingecko",
                        updated_at=now_iso,
                    )
                )
                updated += 1

        return updated, cached_used, errors

    def _fetch_yahoo_single(
        self, ticker: str, asset_class: AssetClass
    ) -> tuple[bool, str]:
        """Fetch an anonymous stock/ETF quote from Yahoo Finance v8 chart API."""
        encoded_ticker = urllib.parse.quote(ticker, safe="")
        url = YAHOO_CHART_URL_TEMPLATE.format(ticker=encoded_ticker)
        headers = {
            "Accept": "application/json",
            "User-Agent": BROWSER_USER_AGENT,
        }
        req = urllib.request.Request(url, headers=headers, method="GET")

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw_body = resp.read().decode("utf-8")
            payload = json.loads(raw_body)
            chart = payload.get("chart", {})
            results = chart.get("result") or []
            if not results or not isinstance(results[0], dict):
                raise ValueError("Missing chart result payload.")
            meta = results[0].get("meta", {})
            raw_price = meta.get("regularMarketPrice")
            if raw_price is None:
                raise ValueError("Missing regularMarketPrice.")

            price = _safe_decimal(raw_price, default=Decimal("-1"))
            if price < Decimal("0"):
                raise ValueError("Negative market price.")

            raw_prev = meta.get("chartPreviousClose")
            if raw_prev is None:
                raw_prev = meta.get("previousClose")

            prev_close = _safe_decimal(raw_prev, default=Decimal("0"))
            if prev_close > Decimal("0"):
                change_pct = quantize_usd(((price - prev_close) / prev_close) * Decimal("100"))
            else:
                change_pct = Decimal("0.00")

            self.db.upsert_quote(
                QuoteSnapshot(
                    ticker=ticker,
                    asset_class=asset_class,
                    price=price,
                    change_24h_pct=change_pct,
                    source="yahoo",
                    updated_at=_utc_now_iso(),
                )
            )
            return True, ""

        except urllib.error.HTTPError as exc:
            msg = f"Yahoo HTTP {exc.code} for {ticker}: kept cached quote."
            logger.warning(msg)
            return False, msg
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError, KeyError) as exc:
            msg = f"Yahoo unavailable for {ticker} ({exc}): kept cached quote."
            logger.warning(msg)
            return False, msg
