"""High-volume 2,000-trade multi-asset portfolio stress benchmark."""

from __future__ import annotations

import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from src.core.alert_engine import LocalAlertEngine
from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.core.report_exporter import (
    export_holdings_csv,
    export_portfolio_json,
    export_realized_gains_csv,
)
from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    AssetClass,
    QuoteSnapshot,
    Transaction,
    TxType,
)


def test_2000_trades_25_assets_stress_benchmark(
    tmp_path: Path,
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
    alert_engine: LocalAlertEngine,
) -> None:
    """Benchmark 2,000 chronological trades across 25 mixed tickers + FIFO, alerts, and all exports."""
    tickers: list[tuple[str, AssetClass, Decimal]] = [
        ("BTC", AssetClass.CRYPTO, Decimal("88000.00")),
        ("ETH", AssetClass.CRYPTO, Decimal("3200.00")),
        ("SOL", AssetClass.CRYPTO, Decimal("185.00")),
        ("ADA", AssetClass.CRYPTO, Decimal("0.85")),
        ("LINK", AssetClass.CRYPTO, Decimal("19.50")),
        ("AVAX", AssetClass.CRYPTO, Decimal("36.00")),
        ("DOT", AssetClass.CRYPTO, Decimal("7.20")),
        ("ATOM", AssetClass.CRYPTO, Decimal("9.40")),
        ("UNI", AssetClass.CRYPTO, Decimal("11.30")),
        ("LTC", AssetClass.CRYPTO, Decimal("105.00")),
        ("AAPL", AssetClass.STOCK, Decimal("225.00")),
        ("NVDA", AssetClass.STOCK, Decimal("138.00")),
        ("MSFT", AssetClass.STOCK, Decimal("430.00")),
        ("GOOGL", AssetClass.STOCK, Decimal("182.00")),
        ("AMZN", AssetClass.STOCK, Decimal("210.00")),
        ("META", AssetClass.STOCK, Decimal("585.00")),
        ("AMD", AssetClass.STOCK, Decimal("155.00")),
        ("TSLA", AssetClass.STOCK, Decimal("265.00")),
        ("JPM", AssetClass.STOCK, Decimal("240.00")),
        ("COST", AssetClass.STOCK, Decimal("910.00")),
        ("VOO", AssetClass.ETF, Decimal("540.00")),
        ("QQQ", AssetClass.ETF, Decimal("505.00")),
        ("VTI", AssetClass.ETF, Decimal("290.00")),
        ("SCHD", AssetClass.ETF, Decimal("84.00")),
        ("USDC", AssetClass.STABLECOIN, Decimal("1.00")),
    ]
    assert len(tickers) == 25

    start_dt = date(2024, 1, 1)
    # Seed 2,000 chronological transactions (80 per ticker across 25 tickers)
    # Insert via db.insert_transaction in chronological order to simulate a populated 2,000-trade vault
    tx_count = 0
    for step in range(80):
        tx_date = (start_dt + timedelta(days=step * 7)).isoformat()
        for idx, (ticker, asset_class, base_price) in enumerate(tickers):
            # Vary price slightly per step
            price_mult = Decimal("0.85") + (Decimal(step % 30) * Decimal("0.01"))
            unit_price = (base_price * price_mult).quantize(Decimal("0.01"))

            if step < 4 or step % 4 != 3:
                if step % 10 == 5 and asset_class in (AssetClass.STOCK, AssetClass.ETF):
                    tx = Transaction(
                        tx_id=None,
                        tx_date=tx_date,
                        ticker=ticker,
                        asset_class=asset_class,
                        tx_type=TxType.DIVIDEND,
                        quantity=Decimal("1"),
                        unit_price=Decimal("4.25"),
                        fee=Decimal("0.00"),
                    )
                elif step % 10 == 6 and asset_class == AssetClass.CRYPTO:
                    tx = Transaction(
                        tx_id=None,
                        tx_date=tx_date,
                        ticker=ticker,
                        asset_class=asset_class,
                        tx_type=TxType.STAKING,
                        quantity=Decimal("0.05000000"),
                        unit_price=unit_price,
                        fee=Decimal("0.00"),
                    )
                else:
                    qty = Decimal("0.02500000") if asset_class == AssetClass.CRYPTO else Decimal("2.5000")
                    fee = Decimal("1.37") if asset_class == AssetClass.CRYPTO else Decimal("0.00")
                    tx = Transaction(
                        tx_id=None,
                        tx_date=tx_date,
                        ticker=ticker,
                        asset_class=asset_class,
                        tx_type=TxType.BUY,
                        quantity=qty,
                        unit_price=unit_price,
                        fee=fee,
                    )
            else:
                # Partial FIFO sell (always smaller than accumulated buys)
                qty = Decimal("0.01333333") if asset_class == AssetClass.CRYPTO else Decimal("1.1111")
                fee = Decimal("0.93") if asset_class == AssetClass.CRYPTO else Decimal("0.47")
                tx = Transaction(
                    tx_id=None,
                    tx_date=tx_date,
                    ticker=ticker,
                    asset_class=asset_class,
                    tx_type=TxType.SELL,
                    quantity=qty,
                    unit_price=(unit_price * Decimal("1.08")).quantize(Decimal("0.01")),
                    fee=fee,
                )
            portfolio_db.insert_transaction(tx)
            tx_count += 1

    assert tx_count == 2000

    # Seed cached market quotes & 20 alert rules
    for ticker, asset_class, base_price in tickers:
        portfolio_db.upsert_quote(
            QuoteSnapshot(ticker, asset_class, base_price, Decimal("1.25"), "cache")
        )
    for idx in range(20):
        ticker, _, base_price = tickers[idx]
        cond = (
            AlertCondition.PRICE_ABOVE
            if idx % 3 == 0
            else (AlertCondition.PRICE_BELOW if idx % 3 == 1 else AlertCondition.ALLOCATION_OVER_PCT)
        )
        thresh = Decimal("5.00") if cond == AlertCondition.ALLOCATION_OVER_PCT else base_price * Decimal("0.95")
        portfolio_db.create_alert_rule(AlertRule(None, ticker, cond, thresh, True, f"Rule {idx}"))

    # Benchmark full computation, alert evaluation, and all 3 exports
    t0 = time.perf_counter()
    summary = portfolio_engine.compute_portfolio()
    triggered = alert_engine.evaluate_alerts(
        portfolio_db.list_alert_rules(),
        portfolio_db.list_quotes(),
        summary,
    )
    export_holdings_csv(summary, tmp_path / "stress_holdings.csv")
    export_realized_gains_csv(summary.realized_sales, tmp_path / "stress_fifo.csv")
    export_portfolio_json(summary, portfolio_db.list_transactions(), tmp_path / "stress_snapshot.json")
    elapsed = time.perf_counter() - t0

    assert len(summary.holdings) == 25
    assert len(summary.realized_sales) > 400
    assert len(triggered) >= 1

    # Sum of allocation weights across all 25 open positions must equal 100.00% (+/- 0.05%)
    total_alloc = sum((h.allocation_pct for h in summary.holdings), Decimal("0.00"))
    assert abs(total_alloc - Decimal("100.00")) <= Decimal("0.05"), f"Allocation drift: {total_alloc}"

    # Every realized lot sale must satisfy exact cent accounting: realized_pnl == total_proceeds - total_cost_basis
    for sale in summary.realized_sales:
        assert sale.realized_pnl == sale.total_proceeds - sale.total_cost_basis, (
            f"Cent mismatch on {sale.ticker} ({sale.sell_date}): "
            f"{sale.realized_pnl} != {sale.total_proceeds} - {sale.total_cost_basis}"
        )

    assert elapsed < 3.5, f"Stress pipeline too slow: {elapsed:.2f}s (limit 3.5s)"
