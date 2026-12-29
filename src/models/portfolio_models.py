"""Strongly-typed Decimal domain models for Cryptocurrency & Stock Portfolio Local Tracker.

All monetary values, share/coin quantities, fees, and P&L figures strictly use
`decimal.Decimal` (never IEEE-754 `float`) to preserve exact precision across
fractional crypto units (8 decimals) and equity shares (4 decimals).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any, Optional


def _to_decimal(value: Decimal | str | int) -> Decimal:
    """Convert canonical numeric inputs to Decimal without accepting float drift."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    return Decimal(str(value).strip())


class AssetClass(str, Enum):
    """Supported portfolio asset classes."""

    CRYPTO = "Crypto"
    STOCK = "Stock"
    ETF = "ETF"
    STABLECOIN = "Stablecoin"
    CASH = "Cash"

    @classmethod
    def from_str(cls, raw: str) -> "AssetClass":
        cleaned = raw.strip().lower()
        for member in cls:
            if member.value.lower() == cleaned or member.name.lower() == cleaned:
                return member
        raise ValueError(f"Unsupported asset class: {raw!r}")


class TxType(str, Enum):
    """Supported portfolio ledger transaction types."""

    BUY = "BUY"
    SELL = "SELL"
    TRANSFER_IN = "TRANSFER_IN"
    TRANSFER_OUT = "TRANSFER_OUT"
    DIVIDEND = "DIVIDEND"
    STAKING = "STAKING"

    @classmethod
    def from_str(cls, raw: str) -> "TxType":
        cleaned = raw.strip().upper().replace(" ", "_").replace("-", "_")
        for member in cls:
            if member.value == cleaned or member.name == cleaned:
                return member
        raise ValueError(f"Unsupported transaction type: {raw!r}")


class AlertCondition(str, Enum):
    """Supported local alert evaluation conditions."""

    PRICE_ABOVE = "Price Above (>=)"
    PRICE_BELOW = "Price Below (<=)"
    ALLOCATION_OVER_PCT = "Allocation Over (%)"

    @classmethod
    def from_str(cls, raw: str) -> "AlertCondition":
        cleaned = raw.strip().lower()
        for member in cls:
            if member.value.lower() == cleaned or member.name.lower() == cleaned:
                return member
        raise ValueError(f"Unsupported alert condition: {raw!r}")


@dataclass
class Transaction:
    """Single immutable portfolio ledger entry."""

    tx_id: Optional[int]
    tx_date: str
    ticker: str
    asset_class: AssetClass
    tx_type: TxType
    quantity: Decimal
    unit_price: Decimal
    fee: Decimal = Decimal("0.00")
    notes: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        self.ticker = self.ticker.strip().upper()
        if isinstance(self.asset_class, str) and not isinstance(self.asset_class, AssetClass):
            self.asset_class = AssetClass.from_str(self.asset_class)
        if isinstance(self.tx_type, str) and not isinstance(self.tx_type, TxType):
            self.tx_type = TxType.from_str(self.tx_type)
        self.quantity = _to_decimal(self.quantity)
        self.unit_price = _to_decimal(self.unit_price)
        self.fee = _to_decimal(self.fee)

    @property
    def gross_amount(self) -> Decimal:
        """Gross USD value of the transaction before fees."""
        return self.quantity * self.unit_price

    def to_dict(self) -> dict[str, Any]:
        return {
            "tx_id": self.tx_id,
            "tx_date": self.tx_date,
            "ticker": self.ticker,
            "asset_class": self.asset_class.value,
            "tx_type": self.tx_type.value,
            "quantity": str(self.quantity),
            "unit_price": str(self.unit_price),
            "fee": str(self.fee),
            "gross_amount": str(self.gross_amount),
            "notes": self.notes,
            "created_at": self.created_at,
        }


@dataclass
class QuoteSnapshot:
    """Cached or freshly fetched market price snapshot for a single ticker."""

    ticker: str
    asset_class: AssetClass
    price: Decimal
    change_24h_pct: Decimal = Decimal("0.00")
    source: str = "cache"
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.ticker = self.ticker.strip().upper()
        if isinstance(self.asset_class, str) and not isinstance(self.asset_class, AssetClass):
            self.asset_class = AssetClass.from_str(self.asset_class)
        self.price = _to_decimal(self.price)
        self.change_24h_pct = _to_decimal(self.change_24h_pct)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "asset_class": self.asset_class.value,
            "price": str(self.price),
            "change_24h_pct": str(self.change_24h_pct),
            "source": self.source,
            "updated_at": self.updated_at,
        }


@dataclass
class RealizedLotSale:
    """FIFO tax-lot disposition record created when units are sold."""

    sell_tx_id: Optional[int]
    sell_date: str
    ticker: str
    asset_class: AssetClass
    quantity_sold: Decimal
    buy_date: str
    cost_basis_per_unit: Decimal
    proceeds_per_unit: Decimal
    total_cost_basis: Decimal
    total_proceeds: Decimal
    realized_pnl: Decimal

    def __post_init__(self) -> None:
        self.ticker = self.ticker.strip().upper()
        if isinstance(self.asset_class, str) and not isinstance(self.asset_class, AssetClass):
            self.asset_class = AssetClass.from_str(self.asset_class)
        self.quantity_sold = _to_decimal(self.quantity_sold)
        self.cost_basis_per_unit = _to_decimal(self.cost_basis_per_unit)
        self.proceeds_per_unit = _to_decimal(self.proceeds_per_unit)
        self.total_cost_basis = _to_decimal(self.total_cost_basis)
        self.total_proceeds = _to_decimal(self.total_proceeds)
        self.realized_pnl = _to_decimal(self.realized_pnl)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sell_tx_id": self.sell_tx_id,
            "sell_date": self.sell_date,
            "ticker": self.ticker,
            "asset_class": self.asset_class.value,
            "quantity_sold": str(self.quantity_sold),
            "buy_date": self.buy_date,
            "cost_basis_per_unit": str(self.cost_basis_per_unit),
            "proceeds_per_unit": str(self.proceeds_per_unit),
            "total_cost_basis": str(self.total_cost_basis),
            "total_proceeds": str(self.total_proceeds),
            "realized_pnl": str(self.realized_pnl),
        }


@dataclass
class HoldingPosition:
    """Aggregated open position metrics for a single ticker."""

    ticker: str
    asset_class: AssetClass
    quantity: Decimal
    avg_cost_basis: Decimal
    total_cost_basis: Decimal
    current_price: Decimal
    change_24h_pct: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    unrealized_pnl_pct: Decimal
    realized_pnl: Decimal
    income_earned: Decimal
    allocation_pct: Decimal
    quote_source: str = "cache"
    quote_updated_at: str = ""

    def __post_init__(self) -> None:
        self.ticker = self.ticker.strip().upper()
        if isinstance(self.asset_class, str) and not isinstance(self.asset_class, AssetClass):
            self.asset_class = AssetClass.from_str(self.asset_class)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "asset_class": self.asset_class.value,
            "quantity": str(self.quantity),
            "avg_cost_basis": str(self.avg_cost_basis),
            "total_cost_basis": str(self.total_cost_basis),
            "current_price": str(self.current_price),
            "change_24h_pct": str(self.change_24h_pct),
            "market_value": str(self.market_value),
            "unrealized_pnl": str(self.unrealized_pnl),
            "unrealized_pnl_pct": str(self.unrealized_pnl_pct),
            "realized_pnl": str(self.realized_pnl),
            "income_earned": str(self.income_earned),
            "allocation_pct": str(self.allocation_pct),
            "quote_source": self.quote_source,
            "quote_updated_at": self.quote_updated_at,
        }


@dataclass
class PortfolioSummary:
    """Complete portfolio valuation, P&L, income, and allocation snapshot."""

    as_of: str
    total_market_value: Decimal
    total_cost_basis: Decimal
    total_unrealized_pnl: Decimal
    total_unrealized_pnl_pct: Decimal
    total_realized_pnl: Decimal
    total_income_earned: Decimal
    change_24h_value: Decimal
    change_24h_pct: Decimal
    holdings: list[HoldingPosition] = field(default_factory=list)
    realized_sales: list[RealizedLotSale] = field(default_factory=list)
    allocation_by_class: dict[str, Decimal] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of,
            "total_market_value": str(self.total_market_value),
            "total_cost_basis": str(self.total_cost_basis),
            "total_unrealized_pnl": str(self.total_unrealized_pnl),
            "total_unrealized_pnl_pct": str(self.total_unrealized_pnl_pct),
            "total_realized_pnl": str(self.total_realized_pnl),
            "total_income_earned": str(self.total_income_earned),
            "change_24h_value": str(self.change_24h_value),
            "change_24h_pct": str(self.change_24h_pct),
            "allocation_by_class": {k: str(v) for k, v in self.allocation_by_class.items()},
            "holdings": [h.to_dict() for h in self.holdings],
            "realized_sales": [s.to_dict() for s in self.realized_sales],
        }


@dataclass
class AlertRule:
    """Local price or allocation drift alert rule."""

    rule_id: Optional[int]
    ticker: str
    condition: AlertCondition
    threshold: Decimal
    enabled: bool = True
    note: str = ""

    def __post_init__(self) -> None:
        self.ticker = self.ticker.strip().upper()
        if isinstance(self.condition, str) and not isinstance(self.condition, AlertCondition):
            self.condition = AlertCondition.from_str(self.condition)
        self.threshold = _to_decimal(self.threshold)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "ticker": self.ticker,
            "condition": self.condition.value,
            "threshold": str(self.threshold),
            "enabled": self.enabled,
            "note": self.note,
        }


@dataclass
class TriggeredAlert:
    """Evaluated alert rule that currently meets its trigger condition."""

    rule: AlertRule
    current_value: Decimal
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule.to_dict(),
            "current_value": str(self.current_value),
            "message": self.message,
        }
