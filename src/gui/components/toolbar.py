"""Top studio action toolbar with market data controls, offline privacy toggle, and exports."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.gui.styles import Fonts, Palette


class StudioToolbar(tk.Frame):
    """Top command bar grouping Market Data & Privacy controls and Data/Export actions."""

    def __init__(
        self,
        parent: tk.Widget,
        on_refresh_quotes: Callable[[], None],
        on_toggle_offline: Callable[[bool], None],
        on_seed_demo: Callable[[], None],
        on_import_csv: Callable[[], None],
        on_export_holdings_csv: Callable[[], None],
        on_export_fifo_csv: Callable[[], None],
        on_export_json: Callable[[], None],
        initial_offline: bool = False,
    ) -> None:
        super().__init__(
            parent,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        self._on_toggle_offline = on_toggle_offline
        self.offline_var = tk.BooleanVar(value=initial_offline)

        # Left brand & privacy badge
        brand_frame = tk.Frame(self, bg=Palette.BG_CARD)
        brand_frame.pack(side=tk.LEFT, padx=(0, 14))

        tk.Label(
            brand_frame,
            text="CRYPTO & STOCK PORTFOLIO",
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_PRIMARY,
            font=Fonts.TITLE,
        ).pack(anchor="w")

        self.mode_badge = tk.Label(
            brand_frame,
            text="",
            font=Fonts.SMALL,
            padx=6,
            pady=1,
        )
        self.mode_badge.pack(anchor="w", pady=(2, 0))

        # Market Data & Privacy group
        market_group = tk.Frame(self, bg=Palette.BG_CARD)
        market_group.pack(side=tk.LEFT, padx=(0, 12))

        self.refresh_btn = ttk.Button(
            market_group,
            text="🔄 Refresh Live Quotes",
            style="Primary.TButton",
            command=on_refresh_quotes,
        )
        self.refresh_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.offline_chk = ttk.Checkbutton(
            market_group,
            text="🛡️ Offline Cache Mode",
            style="Studio.TCheckbutton",
            variable=self.offline_var,
            command=self._handle_offline_toggle,
        )
        self.offline_chk.pack(side=tk.LEFT, padx=(0, 10))

        self.demo_btn = ttk.Button(
            market_group,
            text="✨ Seed Demo Portfolio",
            style="Amber.TButton",
            command=on_seed_demo,
        )
        self.demo_btn.pack(side=tk.LEFT)

        # Right Data & Exports group
        export_group = tk.Frame(self, bg=Palette.BG_CARD)
        export_group.pack(side=tk.RIGHT)

        ttk.Button(
            export_group,
            text="📂 Import Trades CSV...",
            style="Secondary.TButton",
            command=on_import_csv,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            export_group,
            text="📊 Holdings CSV",
            style="Secondary.TButton",
            command=on_export_holdings_csv,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            export_group,
            text="🧾 FIFO Gains CSV",
            style="Secondary.TButton",
            command=on_export_fifo_csv,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            export_group,
            text="💾 Portfolio JSON",
            style="Secondary.TButton",
            command=on_export_json,
        ).pack(side=tk.LEFT)

        self._update_mode_badge()

    def _handle_offline_toggle(self) -> None:
        self._update_mode_badge()
        self._on_toggle_offline(self.offline_var.get())

    def _update_mode_badge(self) -> None:
        if self.offline_var.get():
            self.mode_badge.configure(
                text="AIR-GAPPED CACHE",
                bg=Palette.AMBER,
                fg=Palette.TEXT_DARK,
            )
        else:
            self.mode_badge.configure(
                text="ONLINE (ANON TICKERS)",
                bg=Palette.BG_ELEVATED,
                fg=Palette.EMERALD,
            )

    def set_offline_state(self, is_offline: bool) -> None:
        """Synchronize the checkbox and privacy badge with programmatic state changes."""
        self.offline_var.set(is_offline)
        self._update_mode_badge()

    def set_busy(self, is_busy: bool) -> None:
        """Disable/enable live refresh while a background quote fetch is in flight."""
        if is_busy:
            self.refresh_btn.configure(state=tk.DISABLED, text="⏳ Fetching Quotes...")
        else:
            self.refresh_btn.configure(state=tk.NORMAL, text="🔄 Refresh Live Quotes")
