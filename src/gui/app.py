"""Main Windows desktop application shell for Cryptocurrency & Stock Portfolio Local Tracker."""

from __future__ import annotations

import queue
import tkinter as tk
from tkinter import messagebox
from typing import Optional

from src.core.alert_engine import LocalAlertEngine
from src.core.demo_seeder import seed_demo_portfolio
from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.core.price_fetcher import AnonymousQuoteFetcher
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.toolbar import StudioToolbar
from src.gui.styles import Fonts, Palette, apply_studio_theme
from src.utils.config import AppConfig, get_resource_path, load_config
from src.utils.logger import setup_logger


class PortfolioTrackerApp:
    """High-DPI Windows portfolio studio shell managing local SQLite vault and GUI state."""

    def __init__(self, root: tk.Tk, config: Optional[AppConfig] = None) -> None:
        self.root = root
        self.config = config or load_config()
        self.status_queue: queue.Queue[str] = queue.Queue()
        self.logger = setup_logger(
            log_path=self.config.log_path,
            level=self.config.log_level,
            status_queue=self.status_queue,
        )

        self.db = PortfolioDatabase(self.config.db_path)
        self.engine = PortfolioEngine(self.db)
        self.fetcher = AnonymousQuoteFetcher(
            db=self.db,
            timeout_sec=self.config.quote_timeout_sec,
            coingecko_api_key=self.config.coingecko_demo_api_key,
        )
        self.alert_engine = LocalAlertEngine()

        saved_offline = self.db.get_setting("offline_mode", "")
        if saved_offline:
            self.offline_mode = saved_offline.lower() == "true"
        else:
            self.offline_mode = self.config.offline_mode_default

        self._configure_window()
        apply_studio_theme(self.root)
        self._build_shell()
        self.refresh_view()

    def _configure_window(self) -> None:
        self.root.title("Cryptocurrency & Stock Portfolio Local Tracker")
        self.root.geometry("1360x860")
        self.root.minsize(1100, 720)
        icon_path = get_resource_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.root.iconbitmap(str(icon_path))
            except tk.TclError:
                pass
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_shell(self) -> None:
        container = tk.Frame(self.root, bg=Palette.BG_CANVAS, padx=12, pady=10)
        container.pack(fill=tk.BOTH, expand=True)

        self.toolbar = StudioToolbar(
            container,
            on_refresh_quotes=self.on_refresh_quotes,
            on_toggle_offline=self.on_toggle_offline,
            on_seed_demo=self.on_seed_demo,
            on_import_csv=self.on_import_csv,
            on_export_holdings_csv=self.on_export_holdings_csv,
            on_export_fifo_csv=self.on_export_fifo_csv,
            on_export_json=self.on_export_json,
            initial_offline=self.offline_mode,
        )
        self.toolbar.pack(fill=tk.X, pady=(0, 8))

        self.kpi_strip = KpiStrip(container)
        self.kpi_strip.pack(fill=tk.X, pady=(0, 8))

        self.status_var = tk.StringVar(
            value=f"Local Vault: {self.config.db_path} | Ready"
        )
        status_bar = tk.Label(
            self.root,
            textvariable=self.status_var,
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_MUTED,
            font=Fonts.SMALL,
            anchor="w",
            padx=12,
            pady=4,
        )
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

    def refresh_view(self) -> None:
        """Recompute portfolio summary and update KPI cards."""
        summary = self.engine.compute_portfolio()
        self.kpi_strip.update_summary(summary)

    def on_refresh_quotes(self) -> None:
        self.status_var.set("Quote refresh ready.")

    def on_toggle_offline(self, is_offline: bool) -> None:
        self.offline_mode = is_offline
        self.toolbar.set_offline_state(is_offline)
        self.db.set_setting("offline_mode", "true" if is_offline else "false")
        mode_label = "AIR-GAPPED CACHE" if is_offline else "ONLINE (ANON TICKERS)"
        self.status_var.set(f"Privacy mode switched to: {mode_label}")

    def on_seed_demo(self) -> None:
        stats = seed_demo_portfolio(self.db, self.engine)
        self.refresh_view()
        self.status_var.set(
            f"Demo portfolio seeded: {stats['holdings_count']} holdings, "
            f"{stats['transactions_count']} transactions."
        )

    def on_import_csv(self) -> None:
        messagebox.showinfo("Import", "CSV import will be wired in Sub-Phase 3.4.")

    def on_export_holdings_csv(self) -> None:
        messagebox.showinfo("Export", "Holdings CSV export will be wired in Sub-Phase 3.4.")

    def on_export_fifo_csv(self) -> None:
        messagebox.showinfo("Export", "FIFO Gains CSV export will be wired in Sub-Phase 3.4.")

    def on_export_json(self) -> None:
        messagebox.showinfo("Export", "Portfolio JSON export will be wired in Sub-Phase 3.4.")

    def on_close(self) -> None:
        self.db.close()
        self.root.destroy()
