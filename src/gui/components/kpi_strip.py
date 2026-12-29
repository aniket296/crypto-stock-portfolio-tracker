"""5-card elevated portfolio KPI strip displaying live valuation, P&L, basis, and yield."""

from __future__ import annotations

import tkinter as tk
from decimal import Decimal

from src.gui.styles import Fonts, Palette
from src.models.portfolio_models import PortfolioSummary
from src.utils.config import format_pct, format_signed_usd, format_usd


class _KpiCard(tk.Frame):
    """Single elevated portfolio metric card with accent top stripe."""

    def __init__(self, parent: tk.Widget, title: str, accent_color: str) -> None:
        super().__init__(
            parent,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
        )
        self.accent_bar = tk.Frame(self, bg=accent_color, height=3)
        self.accent_bar.pack(fill=tk.X, side=tk.TOP)

        body = tk.Frame(self, bg=Palette.BG_CARD, padx=12, pady=8)
        body.pack(fill=tk.BOTH, expand=True)

        self.title_lbl = tk.Label(
            body,
            text=title.upper(),
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_MUTED,
            font=Fonts.SMALL,
            anchor="w",
        )
        self.title_lbl.pack(fill=tk.X)

        self.value_lbl = tk.Label(
            body,
            text="$0.00",
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_PRIMARY,
            font=Fonts.KPI_VALUE,
            anchor="w",
        )
        self.value_lbl.pack(fill=tk.X, pady=(3, 2))

        self.sub_lbl = tk.Label(
            body,
            text="—",
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_MUTED,
            font=Fonts.KPI_SUB,
            anchor="w",
        )
        self.sub_lbl.pack(fill=tk.X)

    def set_metrics(
        self,
        value_text: str,
        sub_text: str,
        value_color: str = Palette.TEXT_PRIMARY,
        sub_color: str = Palette.TEXT_MUTED,
        accent_color: str | None = None,
    ) -> None:
        self.value_lbl.configure(text=value_text, fg=value_color)
        self.sub_lbl.configure(text=sub_text, fg=sub_color)
        if accent_color:
            self.accent_bar.configure(bg=accent_color)


class KpiStrip(tk.Frame):
    """Row of 5 responsive KPI summary cards."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, bg=Palette.BG_CANVAS)

        self.card_total_value = _KpiCard(self, "Total Portfolio Value", Palette.BLUE)
        self.card_unrealized = _KpiCard(self, "Unrealized P&L", Palette.EMERALD)
        self.card_realized = _KpiCard(self, "Realized P&L (FIFO)", Palette.EMERALD)
        self.card_cost_basis = _KpiCard(self, "Total Cost Basis", Palette.BLUE)
        self.card_income = _KpiCard(self, "Dividends & Staking", Palette.AMBER)

        cards = [
            self.card_total_value,
            self.card_unrealized,
            self.card_realized,
            self.card_cost_basis,
            self.card_income,
        ]
        for idx, card in enumerate(cards):
            self.columnconfigure(idx, weight=1, uniform="kpi")
            pad_r = 0 if idx == len(cards) - 1 else 8
            card.grid(row=0, column=idx, sticky="nsew", padx=(0, pad_r))

    def update_summary(self, summary: PortfolioSummary) -> None:
        """Refresh all 5 KPI cards from the latest PortfolioSummary."""
        zero = Decimal("0")

        # 1. Total Portfolio Value + 24h delta
        chg_color = Palette.EMERALD if summary.change_24h_value >= zero else Palette.ROSE
        sub_24h = (
            f"24h: {format_signed_usd(summary.change_24h_value)} "
            f"({format_pct(summary.change_24h_pct)})"
        )
        self.card_total_value.set_metrics(
            value_text=format_usd(summary.total_market_value),
            sub_text=sub_24h,
            value_color=Palette.TEXT_PRIMARY,
            sub_color=chg_color,
        )

        # 2. Unrealized P&L
        unr_pos = summary.total_unrealized_pnl >= zero
        unr_color = Palette.EMERALD if unr_pos else Palette.ROSE
        self.card_unrealized.set_metrics(
            value_text=format_signed_usd(summary.total_unrealized_pnl),
            sub_text=f"Return: {format_pct(summary.total_unrealized_pnl_pct)}",
            value_color=unr_color,
            sub_color=unr_color,
            accent_color=unr_color,
        )

        # 3. Realized P&L (FIFO)
        real_pos = summary.total_realized_pnl >= zero
        real_color = Palette.EMERALD if real_pos else Palette.ROSE
        lots_count = len(summary.realized_sales)
        self.card_realized.set_metrics(
            value_text=format_signed_usd(summary.total_realized_pnl),
            sub_text=f"{lots_count} closed FIFO lot{'s' if lots_count != 1 else ''}",
            value_color=real_color,
            sub_color=Palette.TEXT_MUTED,
            accent_color=real_color,
        )

        # 4. Total Cost Basis
        holdings_count = len(summary.holdings)
        self.card_cost_basis.set_metrics(
            value_text=format_usd(summary.total_cost_basis),
            sub_text=f"{holdings_count} active position{'s' if holdings_count != 1 else ''}",
            value_color=Palette.TEXT_PRIMARY,
            sub_color=Palette.BLUE,
        )

        # 5. Dividends & Staking
        self.card_income.set_metrics(
            value_text=format_usd(summary.total_income_earned),
            sub_text="Cumulative passive yield",
            value_color=Palette.AMBER,
            sub_color=Palette.TEXT_MUTED,
        )
