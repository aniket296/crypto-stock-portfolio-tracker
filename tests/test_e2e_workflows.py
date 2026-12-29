"""Full-stack End-to-End (E2E) GUI-to-SQLite workflow tests for Cryptocurrency & Stock Portfolio Local Tracker."""

from __future__ import annotations

import csv
import json
import os
import time
import tkinter as tk
import urllib.request
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

import pytest

from src.gui.app import PortfolioTrackerApp
from src.utils.config import load_config


class _MockHTTPResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_MockHTTPResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def _pump_until(root: tk.Tk, condition: Any, timeout_sec: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        root.update()
        if condition():
            return True
        time.sleep(0.02)
    return bool(condition())


def test_e2e_app_boot_and_windows_sqlite_lock_release(tmp_path: Path) -> None:
    """Boot full App, verify all studio sections initialize, and verify on_close() releases SQLite file locks."""
    cfg = load_config(studio_dir=tmp_path)
    root = tk.Tk()
    root.withdraw()
    app = PortfolioTrackerApp(root, config=cfg)
    try:
        root.update_idletasks()
        assert app.toolbar is not None
        assert app.kpi_strip is not None
        assert app.charts is not None
        assert app.workspace is not None
        assert cfg.db_path.exists()
    finally:
        app.on_close()

    # Confirm Windows SQLite WAL handles are fully released by removing the database file
    os.remove(cfg.db_path)
    assert not cfg.db_path.exists()


def test_e2e_seed_demo_portfolio_syncs_studio_and_alert_banner(tmp_path: Path) -> None:
    """Seed Demo Portfolio must sync KPI strip, alert banner, canvas charts, and all 4 tabs."""
    cfg = load_config(studio_dir=tmp_path)
    root = tk.Tk()
    root.withdraw()
    app = PortfolioTrackerApp(root, config=cfg)
    try:
        app.on_seed_demo(confirm=False)
        root.update()

        assert app.kpi_strip.card_total_value.value_lbl.cget("text") != "$0.00"
        assert app.kpi_strip.card_unrealized.value_lbl.cget("text") != "$0.00"
        assert app.kpi_strip.card_realized.value_lbl.cget("text") != "$0.00"
        assert app.kpi_strip.card_income.value_lbl.cget("text") != "$0.00"

        # Triggered alert banner must be active for demo BTC alert
        assert "LOCAL ALERTS TRIGGERED" in app.alert_banner_lbl.cget("text")
        assert app.alert_banner.winfo_manager() == "pack"

        # Charts & all 4 tabs populated
        assert len(app.charts.alloc_canvas.find_all()) > 0
        assert len(app.charts.pnl_canvas.find_all()) > 0
        assert len(app.workspace.holdings_tree.get_children()) == 7
        assert len(app.workspace.tx_tree.get_children()) >= 10
        assert len(app.workspace.watchlist_tree.get_children()) == 3
        assert len(app.workspace.alerts_tree.get_children()) == 3
        assert len(app.workspace.fifo_tree.get_children()) == 2
    finally:
        app.on_close()


def test_e2e_offline_mode_and_background_quote_refresh(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Offline Cache Mode blocks HTTP calls and Online Mode updates UI from background worker."""
    cfg = load_config(studio_dir=tmp_path)
    root = tk.Tk()
    root.withdraw()
    app = PortfolioTrackerApp(root, config=cfg)
    try:
        app.on_seed_demo(confirm=False)
        root.update()
        initial_total = app.kpi_strip.card_total_value.value_lbl.cget("text")

        # 1. Offline Cache Mode: zero network calls allowed
        app.on_toggle_offline(True)
        monkeypatch.setattr(
            urllib.request,
            "urlopen",
            lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Network call in offline mode!")),
        )
        app.on_refresh_quotes()
        root.update()
        assert "Offline Cache Mode active" in app.status_var.get()

        # 2. Online Mode: background thread fetches mocked CoinGecko + Yahoo quotes and updates UI
        app.on_toggle_offline(False)

        def mock_urlopen(req: urllib.request.Request, timeout: int = 8) -> _MockHTTPResponse:
            if "coingecko" in req.full_url:
                return _MockHTTPResponse(
                    {
                        "bitcoin": {"usd": 120000.00, "usd_24h_change": 6.5},
                        "ethereum": {"usd": 4100.00, "usd_24h_change": 3.2},
                        "solana": {"usd": 240.00, "usd_24h_change": 4.8},
                        "chainlink": {"usd": 25.00, "usd_24h_change": 2.0},
                    }
                )
            return _MockHTTPResponse(
                {
                    "chart": {
                        "result": [
                            {"meta": {"regularMarketPrice": 300.00, "chartPreviousClose": 290.00}}
                        ]
                    }
                }
            )

        monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)
        app.on_refresh_quotes()

        completed = _pump_until(root, lambda: not app._quote_worker_active, timeout_sec=4.0)
        assert completed, "Background quote worker did not complete in time"
        assert app.db.get_quote("BTC").price == Decimal("120000.0")
        assert app.kpi_strip.card_total_value.value_lbl.cget("text") != initial_total
    finally:
        app.on_close()


def test_e2e_live_trade_entry_oversell_guard_and_manual_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Record a BUY via Tab 2, trigger oversell error cleanly, and apply Manual Price Override via Tab 1."""
    shown_errors: list[str] = []
    monkeypatch.setattr(messagebox, "showerror", lambda title, msg: shown_errors.append(msg))

    cfg = load_config(studio_dir=tmp_path)
    root = tk.Tk()
    root.withdraw()
    app = PortfolioTrackerApp(root, config=cfg)
    try:
        ws = app.workspace
        # Record BUY 10 AAPL @ $200
        ws.tx_date_var.set("2026-01-10")
        ws.tx_ticker_var.set("AAPL")
        ws.tx_class_var.set("Stock")
        ws.tx_side_var.set("BUY")
        ws.tx_qty_var.set("10")
        ws.tx_price_var.set("200.00")
        ws.tx_fee_var.set("0.00")
        ws.tx_notes_var.set("E2E buy")
        ws._handle_record_trade()
        root.update_idletasks()

        assert len(app._current_summary.holdings) == 1
        assert app._current_summary.holdings[0].quantity == Decimal("10.00000000")

        # Attempt invalid oversell (SELL 25 AAPL) -> clean error dialog, zero crash, intact balance
        ws.tx_date_var.set("2026-01-15")
        ws.tx_ticker_var.set("AAPL")
        ws.tx_class_var.set("Stock")
        ws.tx_side_var.set("SELL")
        ws.tx_qty_var.set("25")
        ws.tx_price_var.set("220.00")
        ws._handle_record_trade()
        root.update_idletasks()

        assert len(shown_errors) == 1
        assert "Insufficient AAPL balance" in shown_errors[0]
        assert app._current_summary.holdings[0].quantity == Decimal("10.00000000")

        # Apply Manual Price Override via Tab 1: AAPL -> $250.00
        ws.override_ticker_var.set("AAPL")
        ws.override_price_var.set("250.00")
        ws.override_chg_var.set("2.50")
        ws._handle_manual_price()
        root.update_idletasks()

        pos = app._current_summary.holdings[0]
        assert pos.market_value == Decimal("2500.00")
        assert pos.unrealized_pnl == Decimal("500.00")
        assert app.kpi_strip.card_total_value.value_lbl.cget("text") == "$2,500.00"
    finally:
        app.on_close()


def test_e2e_csv_import_and_all_exports_round_trip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Import a 3-row trade CSV and export Holdings CSV, FIFO Gains CSV, and Portfolio JSON via App."""
    info_msgs: list[str] = []
    monkeypatch.setattr(messagebox, "showinfo", lambda title, msg: info_msgs.append(msg))

    import_csv = tmp_path / "e2e_trades.csv"
    import_csv.write_text(
        "Date,Ticker,Asset_Class,Side,Quantity,Price,Fee,Notes\n"
        "2026-01-05,MSFT,Stock,BUY,10,400.00,0.00,Lot 1\n"
        "2026-02-05,MSFT,Stock,SELL,4,450.00,2.00,Partial trim\n"
        "2026-02-10,BTC,Crypto,BUY,0.10000000,90000.00,10.00,BTC buy\n",
        encoding="utf-8",
    )

    out_holdings = tmp_path / "e2e_holdings.csv"
    out_fifo = tmp_path / "e2e_fifo.csv"
    out_json = tmp_path / "e2e_snapshot.json"

    cfg = load_config(studio_dir=tmp_path)
    root = tk.Tk()
    root.withdraw()
    app = PortfolioTrackerApp(root, config=cfg)
    try:
        # Import 3-row CSV
        monkeypatch.setattr(filedialog, "askopenfilename", lambda **kw: str(import_csv))
        app.on_import_csv()
        root.update_idletasks()
        assert len(app.db.list_transactions()) == 3
        assert any("Imported 3 trade(s)" in m for m in info_msgs)

        # Export Holdings CSV
        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **kw: str(out_holdings))
        app.on_export_holdings_csv()

        # Export FIFO Gains CSV
        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **kw: str(out_fifo))
        app.on_export_fifo_csv()

        # Export Portfolio JSON
        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **kw: str(out_json))
        app.on_export_json()

        with out_holdings.open("r", encoding="utf-8-sig", newline="") as f:
            h_rows = list(csv.DictReader(f))
        assert len(h_rows) == 2

        with out_fifo.open("r", encoding="utf-8-sig", newline="") as f:
            f_rows = list(csv.DictReader(f))
        assert len(f_rows) == 1
        assert f_rows[0]["Ticker"] == "MSFT"
        assert Decimal(f_rows[0]["Realized_PnL"]) == Decimal("198.00")

        snap = json.loads(out_json.read_text(encoding="utf-8"))
        assert snap["schema_version"] == "1.0"
        assert len(snap["transactions"]) == 3
        assert len(snap["summary"]["holdings"]) == 2
    finally:
        app.on_close()
