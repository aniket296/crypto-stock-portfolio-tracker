"""Unit tests for demo portfolio seeder, trade CSV importer, and CSV/JSON exporters."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from src.core.alert_engine import LocalAlertEngine
from src.core.demo_seeder import seed_demo_portfolio
from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.core.report_exporter import (
    export_holdings_csv,
    export_portfolio_json,
    export_realized_gains_csv,
    import_trades_csv,
)


def test_demo_seeder_populates_complete_portfolio(
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
    alert_engine: LocalAlertEngine,
) -> None:
    """Verify demo seeder creates mixed holdings, FIFO sales, watchlist, and at least 1 triggered alert."""
    stats = seed_demo_portfolio(portfolio_db, portfolio_engine)
    assert stats["holdings_count"] == 7
    assert stats["watchlist_count"] == 3
    assert stats["alerts_count"] == 3
    assert stats["transactions_count"] >= 10

    summary = portfolio_engine.compute_portfolio()
    assert summary.total_market_value > Decimal("0")
    assert len(summary.realized_sales) == 2
    assert summary.total_income_earned > Decimal("0")

    triggered = alert_engine.evaluate_alerts(
        portfolio_db.list_alert_rules(),
        portfolio_db.list_quotes(),
        summary,
    )
    assert len(triggered) >= 1


def test_trade_csv_importer_handles_valid_and_invalid_rows(
    tmp_path: Path,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Verify CSV trade importer cleans currency formatting and reports invalid/oversell rows cleanly."""
    csv_file = tmp_path / "trades.csv"
    csv_file.write_text(
        "Date,Ticker,Asset_Class,Side,Quantity,Price,Fee,Notes\n"
        "2025-01-05,MSFT,Stock,BUY,10,\"$410.50\",$0.00,Initial buy\n"
        "2025-02-05,MSFT,Stock,SELL,4,$435.00,$1.00,Partial trim\n"
        "2025-03-05,MSFT,Stock,SELL,50,$440.00,$0.00,Invalid oversell\n",
        encoding="utf-8",
    )

    result = import_trades_csv(csv_file, portfolio_engine)
    assert result["imported_count"] == 2
    assert result["skipped_rows"] == 1
    assert len(result["errors"]) == 1

    summary = portfolio_engine.compute_portfolio()
    assert len(summary.holdings) == 1
    assert summary.holdings[0].ticker == "MSFT"
    assert summary.holdings[0].quantity == Decimal("6.00000000")


def test_holdings_realized_and_json_exports(
    tmp_path: Path,
    portfolio_db: PortfolioDatabase,
    portfolio_engine: PortfolioEngine,
) -> None:
    """Verify Holdings CSV, Realized Gains (FIFO) CSV, and Portfolio JSON exports."""
    seed_demo_portfolio(portfolio_db, portfolio_engine)
    summary = portfolio_engine.compute_portfolio()
    txs = portfolio_db.list_transactions()

    holdings_csv = tmp_path / "holdings.csv"
    realized_csv = tmp_path / "realized_fifo.csv"
    snapshot_json = tmp_path / "portfolio_snapshot.json"

    export_holdings_csv(summary, holdings_csv)
    export_realized_gains_csv(summary.realized_sales, realized_csv)
    export_portfolio_json(summary, txs, snapshot_json)

    with holdings_csv.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 7
    assert "Ticker" in rows[0] and "Unrealized_PnL_USD" in rows[0]

    with realized_csv.open("r", encoding="utf-8-sig", newline="") as f:
        sale_rows = list(csv.DictReader(f))
    assert len(sale_rows) == 2
    assert "Realized_PnL" in sale_rows[0]

    payload = json.loads(snapshot_json.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.0"
    assert len(payload["summary"]["holdings"]) == 7
    assert len(payload["transactions"]) == len(txs)
