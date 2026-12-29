"""One-click demo mixed Crypto & Stock portfolio seeder with historical trades and offline quotes."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    AssetClass,
    QuoteSnapshot,
    Transaction,
    TxType,
)


def seed_demo_portfolio(db: PortfolioDatabase, engine: PortfolioEngine) -> dict[str, int]:
    """Wipe existing ledger data and seed a realistic mixed Crypto & Stock demo portfolio."""
    db.clear_all_data()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    demo_transactions = [
        # Equities & ETFs
        Transaction(
            tx_id=None,
            tx_date="2025-02-14",
            ticker="VOO",
            asset_class=AssetClass.ETF,
            tx_type=TxType.BUY,
            quantity=Decimal("14"),
            unit_price=Decimal("462.50"),
            fee=Decimal("0.00"),
            notes="Core S&P 500 ETF allocation",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-03-10",
            ticker="AAPL",
            asset_class=AssetClass.STOCK,
            tx_type=TxType.BUY,
            quantity=Decimal("22"),
            unit_price=Decimal("178.40"),
            fee=Decimal("0.00"),
            notes="Initial Apple position",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-04-04",
            ticker="NVDA",
            asset_class=AssetClass.STOCK,
            tx_type=TxType.BUY,
            quantity=Decimal("40"),
            unit_price=Decimal("88.50"),
            fee=Decimal("0.00"),
            notes="Lot 1 — AI infrastructure thesis",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-06-18",
            ticker="NVDA",
            asset_class=AssetClass.STOCK,
            tx_type=TxType.BUY,
            quantity=Decimal("25"),
            unit_price=Decimal("118.20"),
            fee=Decimal("0.00"),
            notes="Lot 2 — post-split add",
        ),
        # Crypto multi-lot buys
        Transaction(
            tx_id=None,
            tx_date="2025-01-20",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("0.12000000"),
            unit_price=Decimal("64200.00"),
            fee=Decimal("18.50"),
            notes="Cold storage DCA lot 1",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-05-12",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("0.08000000"),
            unit_price=Decimal("78500.00"),
            fee=Decimal("14.00"),
            notes="Cold storage DCA lot 2",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-04-22",
            ticker="ETH",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("2.40000000"),
            unit_price=Decimal("3280.00"),
            fee=Decimal("11.20"),
            notes="Ethereum core stake",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-05-28",
            ticker="SOL",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("24.00000000"),
            unit_price=Decimal("142.00"),
            fee=Decimal("4.50"),
            notes="Solana validator delegation",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-06-01",
            ticker="USDC",
            asset_class=AssetClass.STABLECOIN,
            tx_type=TxType.BUY,
            quantity=Decimal("3500.0000"),
            unit_price=Decimal("1.00"),
            fee=Decimal("0.00"),
            notes="Dry powder reserve",
        ),
        # Partial FIFO Sells (generating real realized capital gains)
        Transaction(
            tx_id=None,
            tx_date="2025-09-15",
            ticker="NVDA",
            asset_class=AssetClass.STOCK,
            tx_type=TxType.SELL,
            quantity=Decimal("20"),
            unit_price=Decimal("134.80"),
            fee=Decimal("1.25"),
            notes="Rebalance trim from oldest FIFO lot",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-10-20",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.SELL,
            quantity=Decimal("0.04500000"),
            unit_price=Decimal("91400.00"),
            fee=Decimal("9.80"),
            notes="Profit taking on BTC rally",
        ),
        # Passive Yield: Dividend & Staking
        Transaction(
            tx_id=None,
            tx_date="2025-09-30",
            ticker="VOO",
            asset_class=AssetClass.ETF,
            tx_type=TxType.DIVIDEND,
            quantity=Decimal("14"),
            unit_price=Decimal("1.68"),
            fee=Decimal("0.00"),
            notes="Q3 Vanguard S&P 500 distribution",
        ),
        Transaction(
            tx_id=None,
            tx_date="2025-11-01",
            ticker="SOL",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.STAKING,
            quantity=Decimal("1.35000000"),
            unit_price=Decimal("185.00"),
            fee=Decimal("0.00"),
            notes="Epoch staking yield reward",
        ),
    ]

    for tx in demo_transactions:
        engine.validate_and_record_tx(tx)

    # Cached offline market quotes (including ETH slightly below cost to show both gain & loss bars)
    demo_quotes = [
        QuoteSnapshot("BTC", AssetClass.CRYPTO, Decimal("94850.00"), Decimal("3.42"), "cache", now_iso),
        QuoteSnapshot("ETH", AssetClass.CRYPTO, Decimal("3095.50"), Decimal("-1.85"), "cache", now_iso),
        QuoteSnapshot("SOL", AssetClass.CRYPTO, Decimal("194.25"), Decimal("5.18"), "cache", now_iso),
        QuoteSnapshot("USDC", AssetClass.STABLECOIN, Decimal("1.00"), Decimal("0.00"), "stable_peg", now_iso),
        QuoteSnapshot("AAPL", AssetClass.STOCK, Decimal("229.40"), Decimal("1.14"), "cache", now_iso),
        QuoteSnapshot("NVDA", AssetClass.STOCK, Decimal("139.60"), Decimal("2.87"), "cache", now_iso),
        QuoteSnapshot("VOO", AssetClass.ETF, Decimal("542.80"), Decimal("0.64"), "cache", now_iso),
        # Watchlist quotes
        QuoteSnapshot("MSFT", AssetClass.STOCK, Decimal("436.20"), Decimal("0.92"), "cache", now_iso),
        QuoteSnapshot("AMD", AssetClass.STOCK, Decimal("158.45"), Decimal("-0.74"), "cache", now_iso),
        QuoteSnapshot("LINK", AssetClass.CRYPTO, Decimal("18.75"), Decimal("4.10"), "cache", now_iso),
    ]
    for q in demo_quotes:
        db.upsert_quote(q)

    # Watchlist tickers
    watchlist_items = [
        ("MSFT", AssetClass.STOCK),
        ("AMD", AssetClass.STOCK),
        ("LINK", AssetClass.CRYPTO),
    ]
    for ticker, asset_class in watchlist_items:
        db.add_watchlist(ticker, asset_class)

    # Local alert rules (BTC >= 90,000 triggers immediately to demonstrate the local alert banner)
    demo_alerts = [
        AlertRule(
            rule_id=None,
            ticker="BTC",
            condition=AlertCondition.PRICE_ABOVE,
            threshold=Decimal("90000.00"),
            enabled=True,
            note="Review cold-storage rebalance target",
        ),
        AlertRule(
            rule_id=None,
            ticker="ETH",
            condition=AlertCondition.PRICE_BELOW,
            threshold=Decimal("2800.00"),
            enabled=True,
            note="Accumulation zone trigger",
        ),
        AlertRule(
            rule_id=None,
            ticker="BTC",
            condition=AlertCondition.ALLOCATION_OVER_PCT,
            threshold=Decimal("45.00"),
            enabled=True,
            note="Single-asset concentration guard",
        ),
    ]
    for rule in demo_alerts:
        db.create_alert_rule(rule)

    summary = engine.compute_portfolio()
    return {
        "transactions_count": len(demo_transactions),
        "holdings_count": len(summary.holdings),
        "watchlist_count": len(watchlist_items),
        "alerts_count": len(demo_alerts),
    }
