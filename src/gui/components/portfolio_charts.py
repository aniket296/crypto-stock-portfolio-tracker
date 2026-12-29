"""Pure-Tkinter native tk.Canvas charts for Asset Class Allocation and Per-Holding Unrealized P&L."""

from __future__ import annotations

import tkinter as tk
from decimal import Decimal
from typing import Optional

from src.gui.styles import Fonts, Palette
from src.models.portfolio_models import PortfolioSummary
from src.utils.config import format_pct, format_signed_usd, format_usd


CLASS_COLORS: dict[str, str] = {
    "Crypto": Palette.AMBER,          # #F59E0B
    "Stock": Palette.BLUE,            # #60A5FA
    "ETF": Palette.ETF_TEAL,          # #34D399
    "Stablecoin": Palette.STABLE_VIOLET,  # #A78BFA
    "Cash": Palette.STABLE_VIOLET,    # #A78BFA
}


class PortfolioCharts(tk.Frame):
    """Side-by-side responsive Asset Class Allocation and Per-Holding Unrealized P&L canvas charts."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, bg=Palette.BG_CANVAS)
        self._summary: Optional[PortfolioSummary] = None

        self.columnconfigure(0, weight=1, uniform="chart")
        self.columnconfigure(1, weight=1, uniform="chart")
        self.rowconfigure(0, weight=1)

        # Left card: Asset Class Allocation
        left_card = tk.Frame(
            self,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(
            left_card,
            text="🥧 Asset Class Allocation (%)",
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_PRIMARY,
            font=Fonts.SECTION,
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 4))

        self.alloc_canvas = tk.Canvas(
            left_card,
            bg=Palette.BG_CARD,
            height=155,
            highlightthickness=0,
        )
        self.alloc_canvas.pack(fill=tk.BOTH, expand=True)
        self.alloc_canvas.bind("<Configure>", lambda _e: self._draw_allocation())

        # Right card: Per-Holding Unrealized P&L
        right_card = tk.Frame(
            self,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        right_card.grid(row=0, column=1, sticky="nsew")

        tk.Label(
            right_card,
            text="📈 Per-Holding Unrealized P&L ($)",
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_PRIMARY,
            font=Fonts.SECTION,
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 4))

        self.pnl_canvas = tk.Canvas(
            right_card,
            bg=Palette.BG_CARD,
            height=155,
            highlightthickness=0,
        )
        self.pnl_canvas.pack(fill=tk.BOTH, expand=True)
        self.pnl_canvas.bind("<Configure>", lambda _e: self._draw_pnl())

    def update_summary(self, summary: PortfolioSummary) -> None:
        """Store latest PortfolioSummary and redraw both charts."""
        self._summary = summary
        self._draw_allocation()
        self._draw_pnl()

    def _draw_allocation(self) -> None:
        canvas = self.alloc_canvas
        canvas.delete("all")
        w = max(canvas.winfo_width(), 320)
        h = max(canvas.winfo_height(), 145)

        if self._summary is None or self._summary.total_market_value <= Decimal("0"):
            canvas.create_text(
                w // 2,
                h // 2,
                text="No active holdings yet — record a trade or seed demo portfolio.",
                fill=Palette.TEXT_MUTED,
                font=Fonts.BODY,
            )
            return

        total = self._summary.total_market_value
        # Merge Stablecoin & Cash into a clean display bucket if both exist
        grouped: dict[str, Decimal] = {}
        for cls_name, val in self._summary.allocation_by_class.items():
            if val <= Decimal("0"):
                continue
            bucket = "Stablecoin / Cash" if cls_name in ("Stablecoin", "Cash") else cls_name
            grouped[bucket] = grouped.get(bucket, Decimal("0")) + val

        if not grouped:
            canvas.create_text(
                w // 2,
                h // 2,
                text="No valued asset classes.",
                fill=Palette.TEXT_MUTED,
                font=Fonts.BODY,
            )
            return

        ordered = sorted(grouped.items(), key=lambda kv: kv[1], reverse=True)

        pad_x = 8
        bar_top = 12
        bar_height = 28
        bar_width = max(40, w - 2 * pad_x)

        # Draw segmented horizontal bar
        cursor_x = float(pad_x)
        for idx, (label, val) in enumerate(ordered):
            pct = (val / total) * Decimal("100")
            seg_w = float((val / total) * Decimal(str(bar_width)))
            if idx == len(ordered) - 1:
                x2 = float(pad_x + bar_width)
            else:
                x2 = min(float(pad_x + bar_width), cursor_x + max(seg_w, 2.0))

            color = (
                Palette.STABLE_VIOLET
                if label == "Stablecoin / Cash"
                else CLASS_COLORS.get(label, Palette.BLUE)
            )
            canvas.create_rectangle(
                cursor_x,
                bar_top,
                x2,
                bar_top + bar_height,
                fill=color,
                outline=Palette.BG_CARD,
                width=1,
            )
            if (x2 - cursor_x) >= 48:
                canvas.create_text(
                    (cursor_x + x2) / 2,
                    bar_top + bar_height / 2,
                    text=format_pct(pct, signed=False),
                    fill=Palette.TEXT_DARK,
                    font=Fonts.MONO_BOLD,
                )
            cursor_x = x2

        # Draw legend breakdown rows below the stacked bar
        y = bar_top + bar_height + 16
        row_h = 22
        for label, val in ordered:
            pct = (val / total) * Decimal("100")
            color = (
                Palette.STABLE_VIOLET
                if label == "Stablecoin / Cash"
                else CLASS_COLORS.get(label, Palette.BLUE)
            )
            canvas.create_rectangle(pad_x, y + 3, pad_x + 12, y + 15, fill=color, outline="")
            canvas.create_text(
                pad_x + 20,
                y + 9,
                text=label,
                fill=Palette.TEXT_PRIMARY,
                font=Fonts.BODY_BOLD,
                anchor="w",
            )
            canvas.create_text(
                w - pad_x,
                y + 9,
                text=f"{format_usd(val)}  ({format_pct(pct, signed=False)})",
                fill=Palette.TEXT_MUTED,
                font=Fonts.MONO,
                anchor="e",
            )
            y += row_h

    def _draw_pnl(self) -> None:
        canvas = self.pnl_canvas
        canvas.delete("all")
        w = max(canvas.winfo_width(), 320)
        h = max(canvas.winfo_height(), 145)

        if self._summary is None or not self._summary.holdings:
            canvas.create_text(
                w // 2,
                h // 2,
                text="No unrealized P&L data to plot.",
                fill=Palette.TEXT_MUTED,
                font=Fonts.BODY,
            )
            return

        # Plot top 6 holdings by absolute unrealized P&L (falling back to market value)
        top_holdings = sorted(
            self._summary.holdings,
            key=lambda p: (abs(p.unrealized_pnl), p.market_value),
            reverse=True,
        )[:6]

        max_abs = max((abs(p.unrealized_pnl) for p in top_holdings), default=Decimal("0"))
        label_col_w = 56
        value_col_w = 92
        chart_left = label_col_w + 6
        chart_right = max(chart_left + 80, w - value_col_w - 6)
        zero_x = (chart_left + chart_right) / 2.0
        half_span = max(20.0, (chart_right - chart_left) / 2.0 - 4.0)

        # Zero centerline
        canvas.create_line(
            zero_x,
            6,
            zero_x,
            h - 6,
            fill=Palette.BORDER,
            width=1,
            dash=(3, 2),
        )

        row_count = len(top_holdings)
        usable_h = max(80, h - 16)
        row_step = usable_h / max(1, row_count)
        bar_h = min(16, max(8, row_step * 0.55))

        for idx, pos in enumerate(top_holdings):
            cy = 10 + idx * row_step + row_step / 2.0
            pnl = pos.unrealized_pnl
            is_pos = pnl >= Decimal("0")
            bar_color = Palette.EMERALD if is_pos else Palette.ROSE

            # Ticker label
            canvas.create_text(
                6,
                cy,
                text=pos.ticker,
                fill=Palette.TEXT_PRIMARY,
                font=Fonts.MONO_BOLD,
                anchor="w",
            )

            # Diverging bar
            if max_abs > Decimal("0") and pnl != Decimal("0"):
                ratio = float(abs(pnl) / max_abs)
                bar_len = max(3.0, ratio * half_span)
                if is_pos:
                    x1, x2 = zero_x, zero_x + bar_len
                else:
                    x1, x2 = zero_x - bar_len, zero_x
                canvas.create_rectangle(
                    x1,
                    cy - bar_h / 2.0,
                    x2,
                    cy + bar_h / 2.0,
                    fill=bar_color,
                    outline="",
                )
            else:
                # Zero-P&L marker tick
                canvas.create_rectangle(
                    zero_x - 1,
                    cy - bar_h / 2.0,
                    zero_x + 1,
                    cy + bar_h / 2.0,
                    fill=Palette.TEXT_MUTED,
                    outline="",
                )

            # Formatted dollar P&L readout on the right
            canvas.create_text(
                w - 6,
                cy,
                text=format_signed_usd(pnl),
                fill=bar_color if pnl != Decimal("0") else Palette.TEXT_MUTED,
                font=Fonts.MONO,
                anchor="e",
            )
