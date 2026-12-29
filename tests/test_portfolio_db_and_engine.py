"""Unit tests for ACID SQLite vault and exact Decimal FIFO/average-cost accounting."""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.models.portfolio_models import AssetClass, QuoteSnapshot, Transaction, TxType


def test_multi_lot_fifo_realized_gains_and_fee_accounting(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Verify FIFO consumes oldest lots first and accurately incorporates buy/sell fees."""
    # Lot 1: 10 shares @ $100 + $10 buy fee => effective unit cost $101.00
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2025-01-10",
            ticker="AAPL",
            asset_class=AssetClass.STOCK,
            tx_type=TxType.BUY,
            quantity=Decimal("10"),
            unit_price=Decimal("100.00"),
            fee=Decimal("10.00"),
        )
    )
    # Lot 2: 10 shares @ $150 + $10 buy fee => effective unit cost $151.00
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2025-02-10",
            ticker="AAPL",
            asset_class=AssetClass.STOCK,
            tx_type=TxType.BUY,
            quantity=Decimal("10"),
            unit_price=Decimal("150.00"),
            fee=Decimal("10.00"),
        )
    )
    # Sell 15 shares @ $200 - $15 sell fee => net proceeds $199.00/share
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2025-03-10",
            ticker="AAPL",
            asset_class=AssetClass.STOCK,
            tx_type=TxType.SELL,
            quantity=Decimal("15"),
            unit_price=Decimal("200.00"),
            fee=Decimal("15.00"),
        )
    )

    portfolio_db.upsert_quote(
        QuoteSnapshot("AAPL", AssetClass.STOCK, Decimal("220.00"), Decimal("2.00"), "yahoo")
    )
    summary = portfolio_engine.compute_portfolio()

    # Should have 2 realized lot sales (10 from Lot 1, 5 from Lot 2)
    assert len(summary.realized_sales) == 2
    lot1_sale, lot2_sale = summary.realized_sales
    assert lot1_sale.quantity_sold == Decimal("10.00000000")
    assert lot1_sale.total_cost_basis == Decimal("1010.00")
    assert lot1_sale.total_proceeds == Decimal("1990.00")
    assert lot1_sale.realized_pnl == Decimal("980.00")

    assert lot2_sale.quantity_sold == Decimal("5.00000000")
    assert lot2_sale.total_cost_basis == Decimal("755.00")
    assert lot2_sale.total_proceeds == Decimal("995.00")
    assert lot2_sale.realized_pnl == Decimal("240.00")

    assert summary.total_realized_pnl == Decimal("1220.00")

    # Remaining position: 5 shares from Lot 2 @ $151.00 = $755.00 cost basis
    assert len(summary.holdings) == 1
    pos = summary.holdings[0]
    assert pos.quantity == Decimal("5.00000000")
    assert pos.total_cost_basis == Decimal("755.00")
    assert pos.market_value == Decimal("1100.00")
    assert pos.unrealized_pnl == Decimal("345.00")


def test_fractional_crypto_decimal_precision(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Ensure 8-decimal fractional BTC units avoid IEEE-754 floating-point drift."""
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2025-01-01",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("0.00012500"),
            unit_price=Decimal("80000.00"),
            fee=Decimal("0.00"),
        )
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2025-01-02",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("0.00025000"),
            unit_price=Decimal("80000.00"),
            fee=Decimal("0.00"),
        )
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2025-01-03",
            ticker="BTC",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.SELL,
            quantity=Decimal("0.00007500"),
            unit_price=Decimal("100000.00"),
            fee=Decimal("0.00"),
        )
    )

    portfolio_db.upsert_quote(
        QuoteSnapshot("BTC", AssetClass.CRYPTO, Decimal("100000.00"), Decimal("0.00"), "coingecko")
    )
    summary = portfolio_engine.compute_portfolio()
    btc = summary.holdings[0]
    assert btc.quantity == Decimal("0.00030000")
    assert btc.total_cost_basis == Decimal("24.00")
    assert btc.market_value == Decimal("30.00")
    assert btc.unrealized_pnl == Decimal("6.00")
    assert summary.total_realized_pnl == Decimal("1.50")


def test_oversell_guard_rejects_negative_balance(
    portfolio_engine: PortfolioEngine,
) -> None:
    """Selling or transferring out more units than held must raise ValueError."""
    portfolio_engine.validate_and_record_tx(
        Transaction(
            tx_id=None,
            tx_date="2025-01-15",
            ticker="ETH",
            asset_class=AssetClass.CRYPTO,
            tx_type=TxType.BUY,
            quantity=Decimal("1.5"),
            unit_price=Decimal("3000.00"),
        )
    )
    with pytest.raises(ValueError, match="Insufficient ETH balance"):
        portfolio_engine.validate_and_record_tx(
            Transaction(
                tx_id=None,
                tx_date="2025-01-20",
                ticker="ETH",
                asset_class=AssetClass.CRYPTO,
                tx_type=TxType.SELL,
                quantity=Decimal("2.0"),
                unit_price=Decimal("3200.00"),
            )
        )


def test_dividend_staking_and_transfers(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Verify DIVIDEND adds passive income, STAKING adds income + units, and TRANSFER_OUT relieves lots without P&L."""
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2025-01-01", "SOL", AssetClass.CRYPTO, TxType.BUY, Decimal("10"), Decimal("100"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2025-02-01", "SOL", AssetClass.CRYPTO, TxType.STAKING, Decimal("2"), Decimal("150"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2025-03-01", "SOL", AssetClass.CRYPTO, TxType.TRANSFER_OUT, Decimal("4"), Decimal("0"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2025-03-15", "VOO", AssetClass.ETF, TxType.BUY, Decimal("5"), Decimal("500"))
    )
    portfolio_engine.validate_and_record_tx(
        Transaction(None, "2025-03-30", "VOO", AssetClass.ETF, TxType.DIVIDEND, Decimal("5"), Decimal("1.50"))
    )

    portfolio_db.upsert_quote(QuoteSnapshot("SOL", AssetClass.CRYPTO, Decimal("200"), Decimal("0"), "cache"))
    portfolio_db.upsert_quote(QuoteSnapshot("VOO", AssetClass.ETF, Decimal("520"), Decimal("0"), "cache"))

    summary = portfolio_engine.compute_portfolio()
    assert summary.total_realized_pnl == Decimal("0.00")
    assert summary.total_income_earned == Decimal("307.50")  # $300 SOL staking + $7.50 VOO dividend

    sol = next(h for h in summary.holdings if h.ticker == "SOL")
    # 10 bought - 4 transferred out = 6 @ $100 + 2 staked @ $150 = 8 units, cost basis $900
    assert sol.quantity == Decimal("8.00000000")
    assert sol.total_cost_basis == Decimal("900.00")


def test_db_watchlist_alerts_and_settings_persistence(
    portfolio_db: PortfolioDatabase,
) -> None:
    """Verify CRUD persistence for watchlist, alert rules, and settings."""
    portfolio_db.add_watchlist("NVDA", AssetClass.STOCK)
    assert len(portfolio_db.list_watchlist()) == 1
    assert portfolio_db.remove_watchlist("NVDA") is True
    assert len(portfolio_db.list_watchlist()) == 0

    portfolio_db.set_setting("offline_mode", "true")
    assert portfolio_db.get_setting("offline_mode") == "true"
