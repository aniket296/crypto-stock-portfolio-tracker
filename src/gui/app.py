"""Full-featured Windows desktop application controller for Cryptocurrency & Stock Portfolio Local Tracker."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from decimal import Decimal
from tkinter import filedialog, messagebox
from typing import Any, Optional

from src.core.alert_engine import LocalAlertEngine
from src.core.demo_seeder import seed_demo_portfolio
from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.core.price_fetcher import AnonymousQuoteFetcher
from src.core.report_exporter import (
    export_holdings_csv,
    export_portfolio_json,
    export_realized_gains_csv,
    import_trades_csv,
)
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.portfolio_charts import PortfolioCharts
from src.gui.components.toolbar import StudioToolbar
from src.gui.components.workspace_tabs import WorkspaceTabs
from src.gui.styles import Fonts, Palette, apply_studio_theme
from src.models.portfolio_models import (
    AlertRule,
    AssetClass,
    PortfolioSummary,
    Transaction,
)
from src.utils.config import AppConfig, get_resource_path, load_config
from src.utils.logger import setup_logger


class PortfolioTrackerApp:
    """High-DPI Windows portfolio studio wiring SQLite vault, FIFO engine, background quotes, alerts, and exports."""

    def __init__(self, root: tk.Tk, config: Optional[AppConfig] = None) -> None:
        self.root = root
        self.config = config or load_config()
        self.status_queue: queue.Queue[str] = queue.Queue()
        self._quote_result_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._poll_after_id: Optional[str] = None
        self._quote_worker_active = False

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

        self._current_summary: Optional[PortfolioSummary] = None

        self._configure_window()
        apply_studio_theme(self.root)
        self._build_layout()
        self.refresh_view()
        self._schedule_queue_poll()

    def _configure_window(self) -> None:
        self.root.title("Cryptocurrency & Stock Portfolio Local Tracker")
        self.root.geometry("1380x880")
        self.root.minsize(1120, 740)
        icon_path = get_resource_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.root.iconbitmap(str(icon_path))
            except tk.TclError:
                pass
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_layout(self) -> None:
        self.main_container = tk.Frame(self.root, bg=Palette.BG_CANVAS, padx=12, pady=10)
        self.main_container.pack(fill=tk.BOTH, expand=True)

        # 1. Top Toolbar
        self.toolbar = StudioToolbar(
            self.main_container,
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

        # 2. Triggered Local Alert Banner (dynamically shown only when alerts fire)
        self.alert_banner = tk.Frame(
            self.main_container,
            bg=Palette.ROSE_BG,
            highlightbackground=Palette.ROSE,
            highlightthickness=1,
            padx=12,
            pady=6,
        )
        self.alert_banner_lbl = tk.Label(
            self.alert_banner,
            text="",
            bg=Palette.ROSE_BG,
            fg=Palette.ROSE,
            font=Fonts.BODY_BOLD,
            anchor="w",
            justify=tk.LEFT,
        )
        self.alert_banner_lbl.pack(fill=tk.X)

        # 3. Upper KPI Strip
        self.kpi_strip = KpiStrip(self.main_container)
        self.kpi_strip.pack(fill=tk.X, pady=(0, 8))

        # 4. Middle Dual Canvas Charts
        self.charts = PortfolioCharts(self.main_container)
        self.charts.pack(fill=tk.X, pady=(0, 8))

        # 5. Bottom 4-Tab Workspace
        self.workspace = WorkspaceTabs(
            self.main_container,
            on_manual_price=self.on_manual_price,
            on_record_trade=self.on_record_trade,
            on_delete_trade=self.on_delete_trade,
            on_add_watchlist=self.on_add_watchlist,
            on_remove_watchlist=self.on_remove_watchlist,
            on_add_alert=self.on_add_alert,
            on_toggle_alert=self.on_toggle_alert,
            on_delete_alert=self.on_delete_alert,
        )
        self.workspace.pack(fill=tk.BOTH, expand=True)

        # 6. Bottom Status Bar
        self.status_var = tk.StringVar(
            value=f"Local SQLite Vault: {self.config.db_path} | Privacy Mode: {'AIR-GAPPED CACHE' if self.offline_mode else 'ONLINE (ANON TICKERS)'}"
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

    # ==================================================================
    # View Refresh & Alert Banner
    # ==================================================================
    def refresh_view(self) -> None:
        """Recompute portfolio summary, evaluate local alerts, and refresh all visual widgets."""
        summary = self.engine.compute_portfolio()
        self._current_summary = summary
        transactions = self.db.list_transactions(descending=False)
        watchlist = self.db.list_watchlist()
        quotes = self.db.list_quotes()
        alert_rules = self.db.list_alert_rules()
        triggered = self.alert_engine.evaluate_alerts(alert_rules, quotes, summary)

        self.kpi_strip.update_summary(summary)
        self.charts.update_summary(summary)
        self.workspace.refresh_all(
            summary=summary,
            transactions=transactions,
            watchlist=watchlist,
            quotes=quotes,
            alert_rules=alert_rules,
            triggered_alerts=triggered,
        )
        self._update_alert_banner(triggered)

    def _update_alert_banner(self, triggered: list[Any]) -> None:
        if not triggered:
            self.alert_banner.pack_forget()
            return
        preview = "  |  ".join(t.message for t in triggered[:3])
        if len(triggered) > 3:
            preview += f"  (+{len(triggered) - 3} more)"
        self.alert_banner_lbl.configure(text=f"🚨 LOCAL ALERTS TRIGGERED ({len(triggered)}):  {preview}")
        if not self.alert_banner.winfo_ismapped():
            self.alert_banner.pack(fill=tk.X, pady=(0, 8), before=self.kpi_strip)

    # ==================================================================
    # Background Quote Worker & Polling
    # ==================================================================
    def _collect_tracked_tickers(self) -> dict[str, AssetClass]:
        tickers: dict[str, AssetClass] = {}
        if self._current_summary is not None:
            for h in self._current_summary.holdings:
                tickers[h.ticker] = h.asset_class
        for item in self.db.list_watchlist():
            tickers.setdefault(item["ticker"], AssetClass.from_str(item["asset_class"]))
        return tickers

    def on_refresh_quotes(self) -> None:
        """Fetch anonymous ticker-only quotes on a background thread (or honor offline cache)."""
        if self._quote_worker_active:
            return

        tickers = self._collect_tracked_tickers()
        if not tickers:
            self.status_var.set("No holdings or watchlist tickers to refresh.")
            return

        if self.offline_mode:
            res = self.fetcher.fetch_quotes(tickers, offline_mode=True)
            self.refresh_view()
            self.status_var.set(
                f"Offline Cache Mode active — blocked outbound HTTP calls; using {res['cached_used']} cached quote(s)."
            )
            return

        self._quote_worker_active = True
        self.toolbar.set_busy(True)
        self.status_var.set(f"Fetching anonymous quotes for {len(tickers)} ticker(s)...")

        def _worker() -> None:
            try:
                result = self.fetcher.fetch_quotes(tickers, offline_mode=False)
                self._quote_result_queue.put(result)
            except Exception as exc:
                self._quote_result_queue.put(
                    {"updated": 0, "cached_used": len(tickers), "errors": [str(exc)], "offline": False}
                )

        threading.Thread(target=_worker, daemon=True, name="QuoteFetcherWorker").start()

    def _schedule_queue_poll(self) -> None:
        self._poll_queues()
        self._poll_after_id = self.root.after(100, self._schedule_queue_poll)

    def _poll_queues(self) -> None:
        # Drain quote worker results
        while True:
            try:
                res = self._quote_result_queue.get_nowait()
            except queue.Empty:
                break
            self._quote_worker_active = False
            self.toolbar.set_busy(False)
            self.refresh_view()
            warn_cnt = len(res.get("errors", []))
            if warn_cnt > 0:
                first_warn = res["errors"][0]
                self.status_var.set(
                    f"Quotes updated: {res['updated']} live, {res['cached_used']} cached fallback — {first_warn}"
                )
            else:
                self.status_var.set(
                    f"Live quotes refreshed: {res['updated']} ticker(s) updated & cached locally."
                )

        # Drain logger status queue
        while True:
            try:
                msg = self.status_queue.get_nowait()
                if not self._quote_worker_active:
                    self.status_var.set(msg)
            except queue.Empty:
                break

    # ==================================================================
    # Toolbar & Workspace Callbacks
    # ==================================================================
    def on_toggle_offline(self, is_offline: bool) -> None:
        self.offline_mode = is_offline
        self.toolbar.set_offline_state(is_offline)
        self.db.set_setting("offline_mode", "true" if is_offline else "false")
        mode_label = "AIR-GAPPED CACHE (Zero Outbound HTTP)" if is_offline else "ONLINE (ANON TICKERS)"
        self.status_var.set(f"Privacy mode switched to: {mode_label}")

    def on_seed_demo(self, confirm: bool = True) -> None:
        existing_txs = self.db.list_transactions()
        if confirm and existing_txs:
            proceed = messagebox.askyesno(
                "Seed Demo Portfolio",
                "Seeding the demo portfolio will replace all current transactions, quotes, watchlist items, and alert rules in your local vault.\n\nContinue?",
            )
            if not proceed:
                return
        stats = seed_demo_portfolio(self.db, self.engine)
        self.refresh_view()
        self.status_var.set(
            f"Demo portfolio seeded: {stats['holdings_count']} holdings, "
            f"{stats['transactions_count']} trades, {stats['watchlist_count']} watchlist, "
            f"{stats['alerts_count']} alert rules."
        )

    def on_manual_price(
        self, ticker: str, asset_class: AssetClass, price: Decimal, change_24h_pct: Decimal
    ) -> None:
        self.fetcher.set_manual_quote(ticker, asset_class, price, change_24h_pct)
        self.refresh_view()
        self.status_var.set(f"Manual price override saved for {ticker}: ${price:,.2f}")

    def on_record_trade(self, tx: Transaction) -> None:
        saved = self.engine.validate_and_record_tx(tx)
        self.refresh_view()
        self.status_var.set(
            f"Recorded #{saved.tx_id}: {saved.tx_type.value} {saved.quantity} {saved.ticker} @ ${saved.unit_price}"
        )

    def on_delete_trade(self, tx_id: int) -> None:
        if self.db.delete_transaction(tx_id):
            self.refresh_view()
            self.status_var.set(f"Deleted transaction #{tx_id}.")

    def on_add_watchlist(self, ticker: str, asset_class: AssetClass) -> None:
        self.db.add_watchlist(ticker, asset_class)
        self.refresh_view()
        self.status_var.set(f"Added {ticker} ({asset_class.value}) to local watchlist.")

    def on_remove_watchlist(self, ticker: str) -> None:
        if self.db.remove_watchlist(ticker):
            self.refresh_view()
            self.status_var.set(f"Removed {ticker} from watchlist.")

    def on_add_alert(self, rule: AlertRule) -> None:
        saved = self.db.create_alert_rule(rule)
        self.refresh_view()
        self.status_var.set(f"Created alert rule #{saved.rule_id} for {saved.ticker}.")

    def on_toggle_alert(self, rule_id: int) -> None:
        new_state = self.db.toggle_alert_rule(rule_id)
        if new_state is not None:
            self.refresh_view()
            self.status_var.set(
                f"Alert rule #{rule_id} {'enabled' if new_state else 'paused'}."
            )

    def on_delete_alert(self, rule_id: int) -> None:
        if self.db.delete_alert_rule(rule_id):
            self.refresh_view()
            self.status_var.set(f"Deleted alert rule #{rule_id}.")

    # ==================================================================
    # CSV Import & Tax/Holdings/JSON Exports
    # ==================================================================
    def on_import_csv(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Import Broker/Exchange Trades CSV",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not file_path:
            return
        try:
            res = import_trades_csv(file_path, self.engine)
            self.refresh_view()
            msg = (
                f"Imported {res['imported_count']} trade(s).\n"
                f"Skipped {res['skipped_rows']} row(s)."
            )
            if res["errors"]:
                preview = "\n".join(res["errors"][:5])
                msg += f"\n\nDetails:\n{preview}"
            messagebox.showinfo("Trade CSV Import Complete", msg)
            self.status_var.set(
                f"CSV import complete: {res['imported_count']} imported, {res['skipped_rows']} skipped."
            )
        except Exception as exc:
            messagebox.showerror("CSV Import Error", str(exc))

    def on_export_holdings_csv(self) -> None:
        if self._current_summary is None:
            return
        file_path = filedialog.asksaveasfilename(
            title="Export Holdings Summary CSV",
            defaultextension=".csv",
            initialfile="portfolio_holdings.csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not file_path:
            return
        export_holdings_csv(self._current_summary, file_path)
        self.status_var.set(f"Exported Holdings Summary CSV to {file_path}")

    def on_export_fifo_csv(self) -> None:
        if self._current_summary is None:
            return
        file_path = filedialog.asksaveasfilename(
            title="Export Realized Capital Gains (FIFO) CSV",
            defaultextension=".csv",
            initialfile="realized_gains_fifo.csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not file_path:
            return
        export_realized_gains_csv(self._current_summary.realized_sales, file_path)
        self.status_var.set(f"Exported FIFO Realized Gains CSV to {file_path}")

    def on_export_json(self) -> None:
        if self._current_summary is None:
            return
        file_path = filedialog.asksaveasfilename(
            title="Export Full Portfolio Snapshot JSON",
            defaultextension=".json",
            initialfile="portfolio_snapshot.json",
            filetypes=[("JSON Files", "*.json")],
        )
        if not file_path:
            return
        export_portfolio_json(self._current_summary, self.db.list_transactions(), file_path)
        self.status_var.set(f"Exported Full Portfolio Snapshot JSON to {file_path}")

    def on_close(self) -> None:
        """Cancel scheduled Tkinter timers, close SQLite vault cleanly, and destroy window."""
        if self._poll_after_id is not None:
            try:
                self.root.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
        self.db.close()
        self.root.destroy()
