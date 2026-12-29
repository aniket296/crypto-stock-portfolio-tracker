"""Trade CSV importer and Holdings / FIFO Realized Gains / Portfolio JSON exporters."""

from __future__ import annotations

import csv
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from src.core.portfolio_engine import PortfolioEngine
from src.models.portfolio_models import (
    AssetClass,
    PortfolioSummary,
    RealizedLotSale,
    Transaction,
    TxType,
)
from src.utils.config import format_qty, quantize_usd


def _clean_decimal_cell(raw: str, default: str = "0") -> Decimal:
    cleaned = raw.strip().replace("$", "").replace(",", "").replace(" ", "")
    if not cleaned:
        return Decimal(default)
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric value: {raw!r}") from exc


def import_trades_csv(csv_path: str | Path, engine: PortfolioEngine) -> dict[str, Any]:
    """Import broker/exchange trade rows from a standard CSV file into the SQLite ledger.

    Expected columns (case-insensitive):
        Date, Ticker, Asset_Class, Side, Quantity, Price, Fee, Notes
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    imported_count = 0
    skipped_rows = 0
    errors: list[str] = []

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return {"imported_count": 0, "skipped_rows": 0, "errors": ["CSV file has no header row."]}

        # Normalize header lookup map
        header_map = {h.strip().lower().replace(" ", "_"): h for h in reader.fieldnames if h}

        def _get(row: dict[str, str], *aliases: str, default: str = "") -> str:
            for alias in aliases:
                actual = header_map.get(alias)
                if actual is not None and row.get(actual) is not None:
                    return str(row[actual]).strip()
            return default

        for row_idx, row in enumerate(reader, start=2):
            if not any(str(v).strip() for v in row.values() if v is not None):
                continue

            try:
                tx_date = _get(row, "date", "tx_date", "trade_date")
                ticker = _get(row, "ticker", "symbol", "asset")
                raw_class = _get(row, "asset_class", "class", "type", default="Stock")
                raw_side = _get(row, "side", "tx_type", "action", default="BUY")
                qty = _clean_decimal_cell(_get(row, "quantity", "qty", "shares", "amount"))
                price = _clean_decimal_cell(_get(row, "price", "unit_price", "execution_price"), default="0")
                fee = _clean_decimal_cell(_get(row, "fee", "commission", "fees"), default="0")
                notes = _get(row, "notes", "memo", "comment", default="")

                tx = Transaction(
                    tx_id=None,
                    tx_date=tx_date,
                    ticker=ticker,
                    asset_class=AssetClass.from_str(raw_class),
                    tx_type=TxType.from_str(raw_side),
                    quantity=qty,
                    unit_price=price,
                    fee=fee,
                    notes=notes,
                )
                engine.validate_and_record_tx(tx)
                imported_count += 1
            except Exception as exc:
                skipped_rows += 1
                errors.append(f"Row {row_idx}: {exc}")

    return {
        "imported_count": imported_count,
        "skipped_rows": skipped_rows,
        "errors": errors,
    }


def export_holdings_csv(summary: PortfolioSummary, csv_path: str | Path) -> None:
    """Export current open holdings summary to a UTF-8-SIG CSV file."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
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
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for h in summary.holdings:
            writer.writerow(
                {
                    "Ticker": h.ticker,
                    "Asset_Class": h.asset_class.value,
                    "Quantity": format_qty(h.quantity),
                    "Avg_Cost_USD": str(quantize_usd(h.avg_cost_basis)),
                    "Current_Price_USD": str(quantize_usd(h.current_price)),
                    "Market_Value_USD": str(quantize_usd(h.market_value)),
                    "Unrealized_PnL_USD": str(quantize_usd(h.unrealized_pnl)),
                    "Unrealized_PnL_Pct": str(quantize_usd(h.unrealized_pnl_pct)),
                    "Realized_PnL_USD": str(quantize_usd(h.realized_pnl)),
                    "Income_USD": str(quantize_usd(h.income_earned)),
                    "Allocation_Pct": str(quantize_usd(h.allocation_pct)),
                    "Quote_Source": h.quote_source,
                }
            )


def export_realized_gains_csv(sales: list[RealizedLotSale], csv_path: str | Path) -> None:
    """Export FIFO realized capital gains/losses tax lots to a UTF-8-SIG CSV file."""
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "Sell_Date",
        "Ticker",
        "Asset_Class",
        "Quantity_Sold",
        "Buy_Date",
        "Cost_Basis_Per_Unit",
        "Proceeds_Per_Unit",
        "Total_Cost_Basis",
        "Total_Proceeds",
        "Realized_PnL",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for s in sales:
            writer.writerow(
                {
                    "Sell_Date": s.sell_date,
                    "Ticker": s.ticker,
                    "Asset_Class": s.asset_class.value,
                    "Quantity_Sold": format_qty(s.quantity_sold),
                    "Buy_Date": s.buy_date,
                    "Cost_Basis_Per_Unit": str(quantize_usd(s.cost_basis_per_unit)),
                    "Proceeds_Per_Unit": str(quantize_usd(s.proceeds_per_unit)),
                    "Total_Cost_Basis": str(quantize_usd(s.total_cost_basis)),
                    "Total_Proceeds": str(quantize_usd(s.total_proceeds)),
                    "Realized_PnL": str(quantize_usd(s.realized_pnl)),
                }
            )


def export_portfolio_json(
    summary: PortfolioSummary,
    transactions: list[Transaction],
    json_path: str | Path,
) -> None:
    """Export a complete structured portfolio snapshot including holdings, FIFO lots, and transactions."""
    path = Path(json_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1.0",
        "summary": summary.to_dict(),
        "transactions": [tx.to_dict() for tx in transactions],
    }
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
