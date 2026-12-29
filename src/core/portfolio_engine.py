"""Exact Decimal FIFO & weighted average-cost portfolio accounting engine."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from src.core.portfolio_db import PortfolioDatabase
from src.models.portfolio_models import (
    AssetClass,
    HoldingPosition,
    PortfolioSummary,
    RealizedLotSale,
    Transaction,
    TxType,
)
from src.utils.config import format_qty, quantize_qty, quantize_usd

ZERO = Decimal("0")
HUNDRED = Decimal("100")


@dataclass
class _FifoLot:
    """Mutable internal FIFO lot representation during chronological replay."""

    buy_date: str
    remaining_qty: Decimal
    unit_cost: Decimal


class PortfolioEngine:
    """Replays chronological ledger transactions using exact Decimal FIFO lot accounting."""

    def __init__(self, db: PortfolioDatabase) -> None:
        self.db = db

    @staticmethod
    def _validate_date(date_str: str) -> None:
        try:
            datetime.strptime(date_str.strip(), "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(
                f"Invalid transaction date {date_str!r}; expected YYYY-MM-DD."
            ) from exc

    def _available_quantity(self, ticker: str, up_to_date: Optional[str] = None) -> Decimal:
        """Compute current open quantity for a ticker up to an optional date."""
        txs = self.db.list_transactions(ticker=ticker, as_of_date=up_to_date)
        qty = ZERO
        for tx in txs:
            if tx.tx_type in (TxType.BUY, TxType.TRANSFER_IN, TxType.STAKING):
                qty += tx.quantity
            elif tx.tx_type in (TxType.SELL, TxType.TRANSFER_OUT):
                qty -= tx.quantity
        return qty

    def validate_and_record_tx(self, tx: Transaction) -> Transaction:
        """Validate transaction invariants, guard against overselling, and persist atomically."""
        self._validate_date(tx.tx_date)

        ticker = tx.ticker.strip().upper()
        if not ticker:
            raise ValueError("Ticker symbol cannot be empty.")

        if tx.quantity <= ZERO:
            raise ValueError(f"Quantity must be greater than zero (got {tx.quantity}).")
        if tx.unit_price < ZERO:
            raise ValueError(f"Unit price cannot be negative (got {tx.unit_price}).")
        if tx.fee < ZERO:
            raise ValueError(f"Fee cannot be negative (got {tx.fee}).")

        if tx.tx_type in (TxType.SELL, TxType.TRANSFER_OUT):
            available = self._available_quantity(ticker, up_to_date=tx.tx_date)
            if tx.quantity > available:
                raise ValueError(
                    f"Insufficient {ticker} balance on {tx.tx_date}: "
                    f"attempted to {tx.tx_type.value} {format_qty(tx.quantity)}, "
                    f"but only {format_qty(available)} available."
                )

            # Also verify no future date drops below zero when inserting a backdated sell
            total_available = self._available_quantity(ticker, up_to_date=None)
            if tx.quantity > total_available:
                raise ValueError(
                    f"Insufficient total {ticker} balance: "
                    f"attempted to {tx.tx_type.value} {format_qty(tx.quantity)}, "
                    f"but only {format_qty(total_available)} held."
                )

        normalized = Transaction(
            tx_id=None,
            tx_date=tx.tx_date.strip(),
            ticker=ticker,
            asset_class=tx.asset_class,
            tx_type=tx.tx_type,
            quantity=quantize_qty(tx.quantity),
            unit_price=tx.unit_price,
            fee=tx.fee,
            notes=tx.notes.strip(),
            created_at=tx.created_at,
        )
        return self.db.insert_transaction(normalized)

    def compute_portfolio(self, as_of_date: Optional[str] = None) -> PortfolioSummary:
        """Replay all transactions chronologically to compute FIFO gains, holdings, and KPIs."""
        txs = self.db.list_transactions(as_of_date=as_of_date, descending=False)
        quotes = self.db.list_quotes()

        lots_by_ticker: dict[str, deque[_FifoLot]] = {}
        asset_class_by_ticker: dict[str, AssetClass] = {}
        last_trade_price_by_ticker: dict[str, Decimal] = {}
        realized_pnl_by_ticker: dict[str, Decimal] = {}
        income_by_ticker: dict[str, Decimal] = {}
        realized_sales: list[RealizedLotSale] = []

        for tx in txs:
            ticker = tx.ticker
            asset_class_by_ticker[ticker] = tx.asset_class
            if tx.unit_price > ZERO:
                last_trade_price_by_ticker[ticker] = tx.unit_price

            lots = lots_by_ticker.setdefault(ticker, deque())
            realized_pnl_by_ticker.setdefault(ticker, ZERO)
            income_by_ticker.setdefault(ticker, ZERO)

            if tx.tx_type == TxType.BUY:
                effective_unit_cost = (tx.quantity * tx.unit_price + tx.fee) / tx.quantity
                lots.append(
                    _FifoLot(
                        buy_date=tx.tx_date,
                        remaining_qty=tx.quantity,
                        unit_cost=effective_unit_cost,
                    )
                )

            elif tx.tx_type == TxType.TRANSFER_IN:
                effective_unit_cost = (
                    (tx.quantity * tx.unit_price + tx.fee) / tx.quantity
                    if tx.quantity > ZERO
                    else ZERO
                )
                lots.append(
                    _FifoLot(
                        buy_date=tx.tx_date,
                        remaining_qty=tx.quantity,
                        unit_cost=effective_unit_cost,
                    )
                )

            elif tx.tx_type == TxType.STAKING:
                reward_value = tx.quantity * tx.unit_price - tx.fee
                income_by_ticker[ticker] += reward_value
                if tx.quantity > ZERO:
                    lots.append(
                        _FifoLot(
                            buy_date=tx.tx_date,
                            remaining_qty=tx.quantity,
                            unit_cost=tx.unit_price,
                        )
                    )

            elif tx.tx_type == TxType.DIVIDEND:
                div_value = tx.quantity * tx.unit_price - tx.fee
                income_by_ticker[ticker] += div_value

            elif tx.tx_type == TxType.SELL:
                qty_to_sell = tx.quantity
                net_proceeds_per_unit = (tx.quantity * tx.unit_price - tx.fee) / tx.quantity

                while qty_to_sell > ZERO and lots:
                    lot = lots[0]
                    consumed = min(lot.remaining_qty, qty_to_sell)
                    total_cost = consumed * lot.unit_cost
                    total_proceeds = consumed * net_proceeds_per_unit
                    pnl = total_proceeds - total_cost

                    realized_sales.append(
                        RealizedLotSale(
                            sell_tx_id=tx.tx_id,
                            sell_date=tx.tx_date,
                            ticker=ticker,
                            asset_class=tx.asset_class,
                            quantity_sold=quantize_qty(consumed),
                            buy_date=lot.buy_date,
                            cost_basis_per_unit=lot.unit_cost,
                            proceeds_per_unit=net_proceeds_per_unit,
                            total_cost_basis=quantize_usd(total_cost),
                            total_proceeds=quantize_usd(total_proceeds),
                            realized_pnl=quantize_usd(pnl),
                        )
                    )
                    realized_pnl_by_ticker[ticker] += pnl

                    lot.remaining_qty -= consumed
                    qty_to_sell -= consumed
                    if lot.remaining_qty <= ZERO:
                        lots.popleft()

            elif tx.tx_type == TxType.TRANSFER_OUT:
                qty_to_remove = tx.quantity
                while qty_to_remove > ZERO and lots:
                    lot = lots[0]
                    consumed = min(lot.remaining_qty, qty_to_remove)
                    lot.remaining_qty -= consumed
                    qty_to_remove -= consumed
                    if lot.remaining_qty <= ZERO:
                        lots.popleft()

        # Build open HoldingPosition objects
        holdings: list[HoldingPosition] = []
        total_market_value = ZERO
        total_cost_basis = ZERO
        total_prev_24h_value = ZERO

        for ticker, lots in lots_by_ticker.items():
            open_qty = sum((lot.remaining_qty for lot in lots), ZERO)
            if open_qty <= ZERO:
                continue

            cost_basis = sum((lot.remaining_qty * lot.unit_cost for lot in lots), ZERO)
            avg_cost = cost_basis / open_qty if open_qty > ZERO else ZERO
            asset_class = asset_class_by_ticker[ticker]

            quote = quotes.get(ticker)
            if quote is not None:
                current_price = quote.price
                change_24h_pct = quote.change_24h_pct
                quote_source = quote.source
                quote_updated_at = quote.updated_at
            else:
                current_price = last_trade_price_by_ticker.get(ticker, ZERO)
                change_24h_pct = ZERO
                quote_source = "trade_fallback"
                quote_updated_at = ""

            market_value = open_qty * current_price
            unrealized_pnl = market_value - cost_basis
            unrealized_pnl_pct = (
                (unrealized_pnl / cost_basis) * HUNDRED if cost_basis > ZERO else ZERO
            )

            # Calculate implied value 24h ago for portfolio 24h delta
            denom = Decimal("1") + (change_24h_pct / HUNDRED)
            prev_val = market_value / denom if denom > ZERO else market_value

            total_market_value += market_value
            total_cost_basis += cost_basis
            total_prev_24h_value += prev_val

            holdings.append(
                HoldingPosition(
                    ticker=ticker,
                    asset_class=asset_class,
                    quantity=quantize_qty(open_qty),
                    avg_cost_basis=avg_cost,
                    total_cost_basis=quantize_usd(cost_basis),
                    current_price=current_price,
                    change_24h_pct=change_24h_pct,
                    market_value=quantize_usd(market_value),
                    unrealized_pnl=quantize_usd(unrealized_pnl),
                    unrealized_pnl_pct=quantize_usd(unrealized_pnl_pct),
                    realized_pnl=quantize_usd(realized_pnl_by_ticker.get(ticker, ZERO)),
                    income_earned=quantize_usd(income_by_ticker.get(ticker, ZERO)),
                    allocation_pct=ZERO,  # computed below once total_market_value is known
                    quote_source=quote_source,
                    quote_updated_at=quote_updated_at,
                )
            )

        # Compute allocation weights and class breakdown
        allocation_by_class: dict[str, Decimal] = {}
        for pos in holdings:
            if total_market_value > ZERO:
                pos.allocation_pct = quantize_usd((pos.market_value / total_market_value) * HUNDRED)
            else:
                pos.allocation_pct = ZERO
            cls_key = pos.asset_class.value
            allocation_by_class[cls_key] = allocation_by_class.get(cls_key, ZERO) + pos.market_value

        # Sort holdings by market value descending
        holdings.sort(key=lambda h: h.market_value, reverse=True)

        total_unrealized_pnl = total_market_value - total_cost_basis
        total_unrealized_pnl_pct = (
            (total_unrealized_pnl / total_cost_basis) * HUNDRED
            if total_cost_basis > ZERO
            else ZERO
        )
        total_realized_pnl = sum(realized_pnl_by_ticker.values(), ZERO)
        total_income_earned = sum(income_by_ticker.values(), ZERO)
        change_24h_value = total_market_value - total_prev_24h_value
        change_24h_pct = (
            (change_24h_value / total_prev_24h_value) * HUNDRED
            if total_prev_24h_value > ZERO
            else ZERO
        )

        as_of = as_of_date or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        return PortfolioSummary(
            as_of=as_of,
            total_market_value=quantize_usd(total_market_value),
            total_cost_basis=quantize_usd(total_cost_basis),
            total_unrealized_pnl=quantize_usd(total_unrealized_pnl),
            total_unrealized_pnl_pct=quantize_usd(total_unrealized_pnl_pct),
            total_realized_pnl=quantize_usd(total_realized_pnl),
            total_income_earned=quantize_usd(total_income_earned),
            change_24h_value=quantize_usd(change_24h_value),
            change_24h_pct=quantize_usd(change_24h_pct),
            holdings=holdings,
            realized_sales=realized_sales,
            allocation_by_class={k: quantize_usd(v) for k, v in allocation_by_class.items()},
        )
