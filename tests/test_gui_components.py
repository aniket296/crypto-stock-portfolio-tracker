"""Automated Tkinter/TTK frontend component, chart, and 4-tab workspace tests."""

from __future__ import annotations

import tkinter as tk
from decimal import Decimal
from tkinter import messagebox
from typing import Any

import pytest

from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.portfolio_charts import PortfolioCharts
from src.gui.components.toolbar import StudioToolbar
from src.gui.components.workspace_tabs import WorkspaceTabs
from src.gui.styles import Palette, apply_studio_theme
from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    AssetClass,
    HoldingPosition,
    PortfolioSummary,
    QuoteSnapshot,
    RealizedLotSale,
    Transaction,
    TriggeredAlert,
    TxType,
)


def _make_holding(
    ticker: str,
    asset_class: AssetClass,
    mv: Decimal,
    pnl: Decimal,
    alloc: Decimal,
) -> HoldingPosition:
    cost = mv - pnl
    pct = (pnl / cost * Decimal("100")) if cost > Decimal("0") else Decimal("0")
    return HoldingPosition(
        ticker=ticker,
        asset_class=asset_class,
        quantity=Decimal("10"),
        avg_cost_basis=cost / Decimal("10"),
        total_cost_basis=cost,
        current_price=mv / Decimal("10"),
        change_24h_pct=Decimal("1.50") if pnl >= Decimal("0") else Decimal("-1.50"),
        market_value=mv,
        unrealized_pnl=pnl,
        unrealized_pnl_pct=pct.quantize(Decimal("0.01")),
        realized_pnl=Decimal("0.00"),
        income_earned=Decimal("0.00"),
        allocation_pct=alloc,
        quote_source="cache",
    )


# ----------------------------------------------------------------------
# 2.1 Toolbar & KPI Strip
# ----------------------------------------------------------------------
def test_toolbar_callbacks_and_privacy_badge() -> None:
    """Verify StudioToolbar buttons, privacy badge transitions, busy state, and all callbacks."""
    root = tk.Tk()
    root.withdraw()
    try:
        apply_studio_theme(root)
        called: list[str] = []
        offline_states: list[bool] = []

        tb = StudioToolbar(
            root,
            on_refresh_quotes=lambda: called.append("refresh"),
            on_toggle_offline=lambda val: offline_states.append(val),
            on_seed_demo=lambda: called.append("seed"),
            on_import_csv=lambda: called.append("import"),
            on_export_holdings_csv=lambda: called.append("holdings_csv"),
            on_export_fifo_csv=lambda: called.append("fifo_csv"),
            on_export_json=lambda: called.append("json"),
            initial_offline=False,
        )
        tb.pack(fill=tk.X)
        root.update_idletasks()

        assert tb.mode_badge.cget("text") == "ONLINE (ANON TICKERS)"

        # Toggle offline via checkbutton handler
        tb.offline_var.set(True)
        tb._handle_offline_toggle()
        assert tb.mode_badge.cget("text") == "AIR-GAPPED CACHE"
        assert offline_states == [True]

        # Programmatic sync back to online
        tb.set_offline_state(False)
        assert tb.mode_badge.cget("text") == "ONLINE (ANON TICKERS)"

        # Busy toggle
        tb.set_busy(True)
        assert str(tb.refresh_btn.cget("state")) == "disabled"
        tb.set_busy(False)
        assert str(tb.refresh_btn.cget("state")) == "normal"

        # Invoke primary buttons
        tb.refresh_btn.invoke()
        tb.demo_btn.invoke()
        assert "refresh" in called and "seed" in called
    finally:
        root.destroy()


def test_kpi_strip_empty_positive_and_negative_states() -> None:
    """Verify KpiStrip renders empty, positive (Emerald), and negative (Rose) summaries cleanly."""
    root = tk.Tk()
    root.withdraw()
    try:
        apply_studio_theme(root)
        kpi = KpiStrip(root)
        kpi.pack(fill=tk.X)
        root.update_idletasks()

        # Empty summary
        empty = PortfolioSummary(
            as_of="2026-01-01",
            total_market_value=Decimal("0.00"),
            total_cost_basis=Decimal("0.00"),
            total_unrealized_pnl=Decimal("0.00"),
            total_unrealized_pnl_pct=Decimal("0.00"),
            total_realized_pnl=Decimal("0.00"),
            total_income_earned=Decimal("0.00"),
            change_24h_value=Decimal("0.00"),
            change_24h_pct=Decimal("0.00"),
        )
        kpi.update_summary(empty)
        root.update_idletasks()
        assert kpi.card_total_value.value_lbl.cget("text") == "$0.00"

        # Positive summary
        pos = PortfolioSummary(
            as_of="2026-01-02",
            total_market_value=Decimal("50000.00"),
            total_cost_basis=Decimal("40000.00"),
            total_unrealized_pnl=Decimal("10000.00"),
            total_unrealized_pnl_pct=Decimal("25.00"),
            total_realized_pnl=Decimal("2500.00"),
            total_income_earned=Decimal("450.00"),
            change_24h_value=Decimal("750.00"),
            change_24h_pct=Decimal("1.52"),
        )
        kpi.update_summary(pos)
        root.update_idletasks()
        assert kpi.card_total_value.value_lbl.cget("text") == "$50,000.00"
        assert kpi.card_unrealized.value_lbl.cget("fg") == Palette.EMERALD
        assert kpi.card_realized.value_lbl.cget("fg") == Palette.EMERALD

        # Negative summary
        neg = PortfolioSummary(
            as_of="2026-01-03",
            total_market_value=Decimal("32000.00"),
            total_cost_basis=Decimal("40000.00"),
            total_unrealized_pnl=Decimal("-8000.00"),
            total_unrealized_pnl_pct=Decimal("-20.00"),
            total_realized_pnl=Decimal("-1200.00"),
            total_income_earned=Decimal("100.00"),
            change_24h_value=Decimal("-600.00"),
            change_24h_pct=Decimal("-1.84"),
        )
        kpi.update_summary(neg)
        root.update_idletasks()
        assert kpi.card_unrealized.value_lbl.cget("fg") == Palette.ROSE
        assert kpi.card_realized.value_lbl.cget("fg") == Palette.ROSE
    finally:
        root.destroy()


# ----------------------------------------------------------------------
# 2.2 Pure-Tkinter Asset Allocation & Diverging P&L Canvas Charts
# ----------------------------------------------------------------------
def test_portfolio_charts_edge_cases_and_resizes() -> None:
    """Verify PortfolioCharts draws cleanly for empty, all-gain, all-loss, mixed, and extreme resize widths."""
    root = tk.Tk()
    root.withdraw()
    try:
        apply_studio_theme(root)
        charts = PortfolioCharts(root)
        charts.pack(fill=tk.BOTH, expand=True)
        root.update_idletasks()

        scenarios = [
            # 1. Empty
            PortfolioSummary(
                "now",
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
            ),
            # 2. All-gain
            PortfolioSummary(
                "now",
                Decimal("100000"),
                Decimal("70000"),
                Decimal("30000"),
                Decimal("42.86"),
                Decimal("0"),
                Decimal("0"),
                Decimal("1000"),
                Decimal("1.01"),
                holdings=[
                    _make_holding("BTC", AssetClass.CRYPTO, Decimal("60000"), Decimal("20000"), Decimal("60")),
                    _make_holding("AAPL", AssetClass.STOCK, Decimal("40000"), Decimal("10000"), Decimal("40")),
                ],
                allocation_by_class={"Crypto": Decimal("60000"), "Stock": Decimal("40000")},
            ),
            # 3. All-loss
            PortfolioSummary(
                "now",
                Decimal("25000"),
                Decimal("35000"),
                Decimal("-10000"),
                Decimal("-28.57"),
                Decimal("0"),
                Decimal("0"),
                Decimal("-500"),
                Decimal("-1.96"),
                holdings=[
                    _make_holding("ETH", AssetClass.CRYPTO, Decimal("15000"), Decimal("-6000"), Decimal("60")),
                    _make_holding("AMD", AssetClass.STOCK, Decimal("10000"), Decimal("-4000"), Decimal("40")),
                ],
                allocation_by_class={"Crypto": Decimal("15000"), "Stock": Decimal("10000")},
            ),
            # 4. Mixed across Crypto, Stock, ETF, Stablecoin
            PortfolioSummary(
                "now",
                Decimal("80000"),
                Decimal("72000"),
                Decimal("8000"),
                Decimal("11.11"),
                Decimal("0"),
                Decimal("0"),
                Decimal("200"),
                Decimal("0.25"),
                holdings=[
                    _make_holding("BTC", AssetClass.CRYPTO, Decimal("30000"), Decimal("9000"), Decimal("37.5")),
                    _make_holding("NVDA", AssetClass.STOCK, Decimal("20000"), Decimal("2000"), Decimal("25.0")),
                    _make_holding("VOO", AssetClass.ETF, Decimal("20000"), Decimal("-3000"), Decimal("25.0")),
                    _make_holding("USDC", AssetClass.STABLECOIN, Decimal("10000"), Decimal("0"), Decimal("12.5")),
                ],
                allocation_by_class={
                    "Crypto": Decimal("30000"),
                    "Stock": Decimal("20000"),
                    "ETF": Decimal("20000"),
                    "Stablecoin": Decimal("10000"),
                },
            ),
        ]

        for summary in scenarios:
            charts.update_summary(summary)
            root.update_idletasks()
            assert len(charts.alloc_canvas.find_all()) > 0
            assert len(charts.pnl_canvas.find_all()) > 0

        # Simulate extreme <Configure> resizes (width=1 and width=900, height=220)
        for w, h in [(1, 10), (900, 220)]:
            charts.alloc_canvas.configure(width=w, height=h)
            charts.pnl_canvas.configure(width=w, height=h)
            root.update_idletasks()
            charts._draw_allocation()
            charts._draw_pnl()
            assert len(charts.alloc_canvas.find_all()) > 0
            assert len(charts.pnl_canvas.find_all()) > 0
    finally:
        root.destroy()


# ----------------------------------------------------------------------
# 2.3 4-Tab Portfolio Ticker Workspace
# ----------------------------------------------------------------------
def test_workspace_all_four_tabs_and_callbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise all 4 WorkspaceTabs panels, filters, form validations, and callbacks."""
    errors_shown: list[str] = []
    monkeypatch.setattr(messagebox, "showerror", lambda title, msg: errors_shown.append(f"{title}: {msg}"))
    monkeypatch.setattr(messagebox, "showwarning", lambda title, msg: errors_shown.append(f"{title}: {msg}"))

    root = tk.Tk()
    root.withdraw()
    try:
        apply_studio_theme(root)
        events: dict[str, list[Any]] = {
            "manual": [],
            "record": [],
            "delete_tx": [],
            "add_wl": [],
            "rem_wl": [],
            "add_al": [],
            "tog_al": [],
            "del_al": [],
        }

        ws = WorkspaceTabs(
            root,
            on_manual_price=lambda t, c, p, chg: events["manual"].append((t, c, p, chg)),
            on_record_trade=lambda tx: events["record"].append(tx),
            on_delete_trade=lambda tx_id: events["delete_tx"].append(tx_id),
            on_add_watchlist=lambda t, c: events["add_wl"].append((t, c)),
            on_remove_watchlist=lambda t: events["rem_wl"].append(t),
            on_add_alert=lambda rule: events["add_al"].append(rule),
            on_toggle_alert=lambda rid: events["tog_al"].append(rid),
            on_delete_alert=lambda rid: events["del_al"].append(rid),
        )
        ws.pack(fill=tk.BOTH, expand=True)
        root.update_idletasks()

        summary = PortfolioSummary(
            as_of="2026-04-01",
            total_market_value=Decimal("50000"),
            total_cost_basis=Decimal("40000"),
            total_unrealized_pnl=Decimal("10000"),
            total_unrealized_pnl_pct=Decimal("25.00"),
            total_realized_pnl=Decimal("1500.00"),
            total_income_earned=Decimal("200.00"),
            change_24h_value=Decimal("500.00"),
            change_24h_pct=Decimal("1.01"),
            holdings=[
                _make_holding("BTC", AssetClass.CRYPTO, Decimal("30000"), Decimal("8000"), Decimal("60")),
                _make_holding("AAPL", AssetClass.STOCK, Decimal("20000"), Decimal("2000"), Decimal("40")),
            ],
            realized_sales=[
                RealizedLotSale(
                    sell_tx_id=2,
                    sell_date="2026-03-15",
                    ticker="AAPL",
                    asset_class=AssetClass.STOCK,
                    quantity_sold=Decimal("5"),
                    buy_date="2026-01-10",
                    cost_basis_per_unit=Decimal("180"),
                    proceeds_per_unit=Decimal("210"),
                    total_cost_basis=Decimal("900.00"),
                    total_proceeds=Decimal("1050.00"),
                    realized_pnl=Decimal("150.00"),
                )
            ],
            allocation_by_class={"Crypto": Decimal("30000"), "Stock": Decimal("20000")},
        )
        txs = [
            Transaction(1, "2026-01-10", "BTC", AssetClass.CRYPTO, TxType.BUY, Decimal("0.5"), Decimal("44000"), Decimal("10"), "Cold buy"),
            Transaction(2, "2026-03-15", "AAPL", AssetClass.STOCK, TxType.SELL, Decimal("5"), Decimal("210"), Decimal("0"), "Trim"),
        ]
        watchlist = [{"ticker": "MSFT", "asset_class": "Stock", "added_at": "2026-01-01"}]
        quotes = {
            "MSFT": QuoteSnapshot("MSFT", AssetClass.STOCK, Decimal("430.00"), Decimal("1.10"), "yahoo"),
        }
        r1 = AlertRule(10, "BTC", AlertCondition.PRICE_ABOVE, Decimal("50000"), True, "Breakout")
        r2 = AlertRule(11, "AAPL", AlertCondition.PRICE_BELOW, Decimal("150"), False, "Paused")
        triggered = [TriggeredAlert(r1, Decimal("60000"), "BTC >= 50000")]

        ws.refresh_all(summary, txs, watchlist, quotes, [r1, r2], triggered)
        root.update_idletasks()

        # Tab 1: Asset class filtering + Manual Price Override
        assert len(ws.holdings_tree.get_children()) == 2
        ws.class_filter_var.set("Crypto")
        ws._render_holdings_rows()
        assert len(ws.holdings_tree.get_children()) == 1
        ws.class_filter_var.set("All")
        ws._render_holdings_rows()
        assert len(ws.holdings_tree.get_children()) == 2

        ws.override_ticker_var.set("BTC")
        ws.override_price_var.set("97500.00")
        ws.override_chg_var.set("3.10")
        ws._handle_manual_price()
        assert len(events["manual"]) == 1
        assert events["manual"][0][0] == "BTC" and events["manual"][0][2] == Decimal("97500.00")

        # Tab 2: Trade Entry validation + valid BUY + Search + Delete
        ws.tx_ticker_var.set("SOL")
        ws.tx_qty_var.set("not_a_number")
        ws._handle_record_trade()
        assert len(errors_shown) == 1  # caught invalid numeric input cleanly

        ws.tx_date_var.set("2026-04-02")
        ws.tx_ticker_var.set("SOL")
        ws.tx_class_var.set("Crypto")
        ws.tx_side_var.set("BUY")
        ws.tx_qty_var.set("5.5")
        ws.tx_price_var.set("185.00")
        ws.tx_fee_var.set("1.25")
        ws.tx_notes_var.set("Staking prep")
        ws._handle_record_trade()
        assert len(events["record"]) == 1
        assert events["record"][0].ticker == "SOL"

        ws.tx_search_var.set("AAPL")
        root.update_idletasks()
        assert len(ws.tx_tree.get_children()) == 1
        ws.tx_search_var.set("")
        root.update_idletasks()
        assert len(ws.tx_tree.get_children()) == 2

        first_tx_iid = ws.tx_tree.get_children()[0]
        ws.tx_tree.selection_set(first_tx_iid)
        ws._handle_delete_trade()
        assert len(events["delete_tx"]) == 1

        # Tab 3: Watchlist + Local Alert Rules
        assert len(ws.watchlist_tree.get_children()) == 1
        ws.wl_ticker_var.set("LINK")
        ws.wl_class_var.set("Crypto")
        ws._handle_add_watchlist()
        assert events["add_wl"] == [("LINK", AssetClass.CRYPTO)]

        ws.watchlist_tree.selection_set(ws.watchlist_tree.get_children()[0])
        ws._handle_remove_watchlist()
        assert events["rem_wl"] == ["MSFT"]

        assert len(ws.alerts_tree.get_children()) == 2
        ws.al_ticker_var.set("ETH")
        ws.al_cond_var.set(AlertCondition.PRICE_BELOW.value)
        ws.al_thresh_var.set("2900")
        ws.al_note_var.set("Dip buy")
        ws._handle_add_alert()
        assert len(events["add_al"]) == 1 and events["add_al"][0].ticker == "ETH"

        first_al_iid = ws.alerts_tree.get_children()[0]
        ws.alerts_tree.selection_set(first_al_iid)
        ws._handle_toggle_alert()
        ws._handle_delete_alert()
        assert events["tog_al"] == [10]
        assert events["del_al"] == [10]

        # Tab 4: FIFO Realized Gains
        assert len(ws.fifo_tree.get_children()) == 1
        assert "+$1,500.00" in ws.fifo_summary_lbl.cget("text")
    finally:
        root.destroy()
