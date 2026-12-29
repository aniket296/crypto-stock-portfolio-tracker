"""4-tab portfolio studio workspace: Holdings Ticker, Trade Log, Watchlist & Alerts, and FIFO Tax Lots."""

from __future__ import annotations

import tkinter as tk
from datetime import date
from decimal import Decimal, InvalidOperation
from tkinter import messagebox, ttk
from typing import Callable, Optional

from src.gui.styles import Fonts, Palette
from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    AssetClass,
    PortfolioSummary,
    QuoteSnapshot,
    Transaction,
    TriggeredAlert,
    TxType,
)
from src.utils.config import format_pct, format_qty, format_signed_usd, format_usd


def _parse_dec_input(raw: str, field_name: str, default: Optional[Decimal] = None) -> Decimal:
    cleaned = raw.strip().replace("$", "").replace(",", "").replace("%", "")
    if not cleaned:
        if default is not None:
            return default
        raise ValueError(f"{field_name} is required.")
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field_name} must be a valid number (got {raw!r}).") from exc


class WorkspaceTabs(ttk.Notebook):
    """4-tab portfolio ticker, trade entry, watchlist/alerts, and FIFO realized gains notebook."""

    def __init__(
        self,
        parent: tk.Widget,
        on_manual_price: Callable[[str, AssetClass, Decimal, Decimal], None],
        on_record_trade: Callable[[Transaction], None],
        on_delete_trade: Callable[[int], None],
        on_add_watchlist: Callable[[str, AssetClass], None],
        on_remove_watchlist: Callable[[str], None],
        on_add_alert: Callable[[AlertRule], None],
        on_toggle_alert: Callable[[int], None],
        on_delete_alert: Callable[[int], None],
    ) -> None:
        super().__init__(parent)

        self._on_manual_price = on_manual_price
        self._on_record_trade = on_record_trade
        self._on_delete_trade = on_delete_trade
        self._on_add_watchlist = on_add_watchlist
        self._on_remove_watchlist = on_remove_watchlist
        self._on_add_alert = on_add_alert
        self._on_toggle_alert = on_toggle_alert
        self._on_delete_alert = on_delete_alert

        self._latest_summary: Optional[PortfolioSummary] = None
        self._latest_transactions: list[Transaction] = []
        self._ticker_class_map: dict[str, AssetClass] = {}

        self._build_holdings_tab()
        self._build_transactions_tab()
        self._build_watchlist_alerts_tab()
        self._build_realized_fifo_tab()

    # ==================================================================
    # Tab 1: Holdings & Live Ticker
    # ==================================================================
    def _build_holdings_tab(self) -> None:
        tab = tk.Frame(self, bg=Palette.BG_CANVAS, padx=6, pady=6)
        self.add(tab, text="💹 Holdings & Live Ticker")

        # Top control bar: Manual Price Override + Asset Class Filter
        top_bar = tk.Frame(
            tab,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        top_bar.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            top_bar,
            text="Manual Price Override:",
            bg=Palette.BG_CARD,
            fg=Palette.AMBER,
            font=Fonts.BODY_BOLD,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.override_ticker_var = tk.StringVar()
        self.override_ticker_cb = ttk.Combobox(
            top_bar,
            textvariable=self.override_ticker_var,
            width=10,
        )
        self.override_ticker_cb.pack(side=tk.LEFT, padx=(0, 6))

        tk.Label(
            top_bar, text="Price ($):", bg=Palette.BG_CARD, fg=Palette.TEXT_MUTED, font=Fonts.SMALL
        ).pack(side=tk.LEFT)
        self.override_price_var = tk.StringVar()
        ttk.Entry(top_bar, textvariable=self.override_price_var, width=11).pack(
            side=tk.LEFT, padx=(3, 6)
        )

        tk.Label(
            top_bar, text="24h %:", bg=Palette.BG_CARD, fg=Palette.TEXT_MUTED, font=Fonts.SMALL
        ).pack(side=tk.LEFT)
        self.override_chg_var = tk.StringVar(value="0.00")
        ttk.Entry(top_bar, textvariable=self.override_chg_var, width=7).pack(
            side=tk.LEFT, padx=(3, 8)
        )

        ttk.Button(
            top_bar,
            text="📌 Set Manual Price",
            style="Secondary.TButton",
            command=self._handle_manual_price,
        ).pack(side=tk.LEFT)

        # Right side: Asset Class Filter
        filter_frame = tk.Frame(top_bar, bg=Palette.BG_CARD)
        filter_frame.pack(side=tk.RIGHT)
        tk.Label(
            filter_frame,
            text="Filter Class:",
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_MUTED,
            font=Fonts.SMALL,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.class_filter_var = tk.StringVar(value="All")
        filter_cb = ttk.Combobox(
            filter_frame,
            textvariable=self.class_filter_var,
            values=["All", "Crypto", "Stock", "ETF", "Stablecoin", "Cash"],
            state="readonly",
            width=12,
        )
        filter_cb.pack(side=tk.LEFT)
        filter_cb.bind("<<ComboboxSelected>>", lambda _e: self._render_holdings_rows())

        # Main Holdings Treeview
        tree_wrap = tk.Frame(tab, bg=Palette.BG_CARD)
        tree_wrap.pack(fill=tk.BOTH, expand=True)

        cols = (
            "ticker",
            "asset_class",
            "quantity",
            "avg_cost",
            "price",
            "chg_24h",
            "market_value",
            "unrealized_pnl",
            "return_pct",
            "weight_pct",
            "source",
        )
        self.holdings_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", selectmode="browse")
        headers = {
            "ticker": ("Ticker", 78, "w"),
            "asset_class": ("Class", 88, "w"),
            "quantity": ("Quantity", 110, "e"),
            "avg_cost": ("Avg Cost", 105, "e"),
            "price": ("Live Price", 105, "e"),
            "chg_24h": ("24h %", 80, "e"),
            "market_value": ("Market Value", 120, "e"),
            "unrealized_pnl": ("Unrealized P&L", 120, "e"),
            "return_pct": ("Return %", 88, "e"),
            "weight_pct": ("Weight %", 80, "e"),
            "source": ("Quote Source", 100, "center"),
        }
        for col_id, (label, width, anchor) in headers.items():
            self.holdings_tree.heading(col_id, text=label)
            self.holdings_tree.column(col_id, width=width, anchor=anchor, stretch=True)

        self.holdings_tree.tag_configure("gain", foreground=Palette.EMERALD)
        self.holdings_tree.tag_configure("loss", foreground=Palette.ROSE)
        self.holdings_tree.tag_configure("flat", foreground=Palette.TEXT_PRIMARY)

        y_scroll = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.holdings_tree.yview)
        self.holdings_tree.configure(yscrollcommand=y_scroll.set)
        self.holdings_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        y_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _handle_manual_price(self) -> None:
        try:
            ticker = self.override_ticker_var.get().strip().upper()
            if not ticker:
                raise ValueError("Select or enter a ticker symbol first.")
            price = _parse_dec_input(self.override_price_var.get(), "Price ($)")
            chg = _parse_dec_input(self.override_chg_var.get(), "24h %", default=Decimal("0.00"))
            asset_class = self._ticker_class_map.get(ticker, AssetClass.STOCK)
            self._on_manual_price(ticker, asset_class, price, chg)
            self.override_price_var.set("")
            self.override_chg_var.set("0.00")
        except ValueError as exc:
            messagebox.showerror("Invalid Manual Quote", str(exc))

    # ==================================================================
    # Tab 2: Transaction Log & Trade Entry
    # ==================================================================
    def _build_transactions_tab(self) -> None:
        tab = tk.Frame(self, bg=Palette.BG_CANVAS, padx=6, pady=6)
        self.add(tab, text="📒 Transaction Log & Trade Entry")

        # Trade Entry Card
        form_card = tk.Frame(
            tab,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        form_card.pack(fill=tk.X, pady=(0, 6))

        row1 = tk.Frame(form_card, bg=Palette.BG_CARD)
        row1.pack(fill=tk.X, pady=(0, 6))

        self.tx_date_var = tk.StringVar(value=date.today().isoformat())
        self.tx_ticker_var = tk.StringVar()
        self.tx_class_var = tk.StringVar(value=AssetClass.CRYPTO.value)
        self.tx_side_var = tk.StringVar(value=TxType.BUY.value)
        self.tx_qty_var = tk.StringVar()
        self.tx_price_var = tk.StringVar()
        self.tx_fee_var = tk.StringVar(value="0.00")
        self.tx_notes_var = tk.StringVar()

        def _labeled_entry(parent: tk.Widget, label: str, var: tk.StringVar, width: int) -> None:
            tk.Label(
                parent, text=label, bg=Palette.BG_CARD, fg=Palette.TEXT_MUTED, font=Fonts.SMALL
            ).pack(side=tk.LEFT, padx=(0, 3))
            ttk.Entry(parent, textvariable=var, width=width).pack(side=tk.LEFT, padx=(0, 10))

        _labeled_entry(row1, "Date:", self.tx_date_var, 11)
        _labeled_entry(row1, "Ticker:", self.tx_ticker_var, 9)

        tk.Label(row1, text="Class:", bg=Palette.BG_CARD, fg=Palette.TEXT_MUTED, font=Fonts.SMALL).pack(
            side=tk.LEFT, padx=(0, 3)
        )
        ttk.Combobox(
            row1,
            textvariable=self.tx_class_var,
            values=[c.value for c in AssetClass],
            state="readonly",
            width=11,
        ).pack(side=tk.LEFT, padx=(0, 10))

        tk.Label(row1, text="Side:", bg=Palette.BG_CARD, fg=Palette.TEXT_MUTED, font=Fonts.SMALL).pack(
            side=tk.LEFT, padx=(0, 3)
        )
        ttk.Combobox(
            row1,
            textvariable=self.tx_side_var,
            values=[t.value for t in TxType],
            state="readonly",
            width=14,
        ).pack(side=tk.LEFT, padx=(0, 10))

        _labeled_entry(row1, "Qty:", self.tx_qty_var, 12)
        _labeled_entry(row1, "Unit Price ($):", self.tx_price_var, 12)
        _labeled_entry(row1, "Fee ($):", self.tx_fee_var, 8)

        row2 = tk.Frame(form_card, bg=Palette.BG_CARD)
        row2.pack(fill=tk.X)

        tk.Label(row2, text="Notes:", bg=Palette.BG_CARD, fg=Palette.TEXT_MUTED, font=Fonts.SMALL).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Entry(row2, textvariable=self.tx_notes_var, width=48).pack(
            side=tk.LEFT, padx=(0, 10), fill=tk.X, expand=True
        )

        ttk.Button(
            row2,
            text="+ Record Trade",
            style="Primary.TButton",
            command=self._handle_record_trade,
        ).pack(side=tk.RIGHT)

        # Search + Delete Bar
        filter_bar = tk.Frame(tab, bg=Palette.BG_CANVAS)
        filter_bar.pack(fill=tk.X, pady=(0, 4))

        tk.Label(
            filter_bar,
            text="Search Ledger (Ticker / Side / Notes):",
            bg=Palette.BG_CANVAS,
            fg=Palette.TEXT_MUTED,
            font=Fonts.SMALL,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.tx_search_var = tk.StringVar()
        self.tx_search_var.trace_add("write", lambda *_: self._render_transaction_rows())
        ttk.Entry(filter_bar, textvariable=self.tx_search_var, width=28).pack(side=tk.LEFT)

        ttk.Button(
            filter_bar,
            text="🗑️ Delete Selected Trade",
            style="Danger.TButton",
            command=self._handle_delete_trade,
        ).pack(side=tk.RIGHT)

        # Transaction History Treeview
        tree_wrap = tk.Frame(tab, bg=Palette.BG_CARD)
        tree_wrap.pack(fill=tk.BOTH, expand=True)

        tx_cols = ("tx_id", "tx_date", "ticker", "asset_class", "tx_type", "quantity", "unit_price", "fee", "gross", "notes")
        self.tx_tree = ttk.Treeview(tree_wrap, columns=tx_cols, show="headings", selectmode="browse")
        tx_headers = {
            "tx_id": ("ID", 46, "center"),
            "tx_date": ("Date", 95, "center"),
            "ticker": ("Ticker", 72, "w"),
            "asset_class": ("Class", 85, "w"),
            "tx_type": ("Side", 105, "center"),
            "quantity": ("Quantity", 105, "e"),
            "unit_price": ("Unit Price", 100, "e"),
            "fee": ("Fee", 72, "e"),
            "gross": ("Gross USD", 110, "e"),
            "notes": ("Notes", 240, "w"),
        }
        for col_id, (label, width, anchor) in tx_headers.items():
            self.tx_tree.heading(col_id, text=label)
            self.tx_tree.column(col_id, width=width, anchor=anchor, stretch=(col_id == "notes"))

        self.tx_tree.tag_configure("buy", foreground=Palette.EMERALD)
        self.tx_tree.tag_configure("sell", foreground=Palette.ROSE)
        self.tx_tree.tag_configure("yield", foreground=Palette.AMBER)
        self.tx_tree.tag_configure("transfer", foreground=Palette.BLUE)

        tx_scroll = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.tx_tree.yview)
        self.tx_tree.configure(yscrollcommand=tx_scroll.set)
        self.tx_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tx_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _handle_record_trade(self) -> None:
        try:
            tx = Transaction(
                tx_id=None,
                tx_date=self.tx_date_var.get().strip(),
                ticker=self.tx_ticker_var.get().strip().upper(),
                asset_class=AssetClass.from_str(self.tx_class_var.get()),
                tx_type=TxType.from_str(self.tx_side_var.get()),
                quantity=_parse_dec_input(self.tx_qty_var.get(), "Quantity"),
                unit_price=_parse_dec_input(self.tx_price_var.get(), "Unit Price ($)", default=Decimal("0")),
                fee=_parse_dec_input(self.tx_fee_var.get(), "Fee ($)", default=Decimal("0")),
                notes=self.tx_notes_var.get().strip(),
            )
            self._on_record_trade(tx)
            self.tx_ticker_var.set("")
            self.tx_qty_var.set("")
            self.tx_price_var.set("")
            self.tx_fee_var.set("0.00")
            self.tx_notes_var.set("")
        except ValueError as exc:
            messagebox.showerror("Trade Validation Error", str(exc))

    def _handle_delete_trade(self) -> None:
        selected = self.tx_tree.selection()
        if not selected:
            messagebox.showwarning("No Selection", "Select a transaction row to delete.")
            return
        values = self.tx_tree.item(selected[0], "values")
        if not values:
            return
        tx_id = int(values[0])
        self._on_delete_trade(tx_id)

    # ==================================================================
    # Tab 3: Watchlist & Local Alerts
    # ==================================================================
    def _build_watchlist_alerts_tab(self) -> None:
        tab = tk.Frame(self, bg=Palette.BG_CANVAS, padx=6, pady=6)
        self.add(tab, text="🔔 Watchlist & Local Alerts")

        tab.columnconfigure(0, weight=4, uniform="wa")
        tab.columnconfigure(1, weight=6, uniform="wa")
        tab.rowconfigure(0, weight=1)

        # Left Panel: Watchlist Ticker
        wl_card = tk.Frame(
            tab,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        wl_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(
            wl_card,
            text="👀 Local Watchlist Ticker",
            bg=Palette.BG_CARD,
            fg=Palette.AMBER,
            font=Fonts.SECTION,
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 6))

        wl_form = tk.Frame(wl_card, bg=Palette.BG_CARD)
        wl_form.pack(fill=tk.X, pady=(0, 6))

        self.wl_ticker_var = tk.StringVar()
        self.wl_class_var = tk.StringVar(value=AssetClass.STOCK.value)

        ttk.Entry(wl_form, textvariable=self.wl_ticker_var, width=10).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Combobox(
            wl_form,
            textvariable=self.wl_class_var,
            values=[c.value for c in AssetClass],
            state="readonly",
            width=11,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            wl_form, text="+ Watch", style="Primary.TButton", command=self._handle_add_watchlist
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            wl_form, text="Remove", style="Secondary.TButton", command=self._handle_remove_watchlist
        ).pack(side=tk.LEFT)

        wl_cols = ("ticker", "asset_class", "price", "chg_24h", "source")
        self.watchlist_tree = ttk.Treeview(wl_card, columns=wl_cols, show="headings", selectmode="browse")
        for cid, (lbl, w, anc) in {
            "ticker": ("Ticker", 74, "w"),
            "asset_class": ("Class", 80, "w"),
            "price": ("Last Quote", 95, "e"),
            "chg_24h": ("24h %", 75, "e"),
            "source": ("Source", 80, "center"),
        }.items():
            self.watchlist_tree.heading(cid, text=lbl)
            self.watchlist_tree.column(cid, width=w, anchor=anc, stretch=True)

        self.watchlist_tree.tag_configure("gain", foreground=Palette.EMERALD)
        self.watchlist_tree.tag_configure("loss", foreground=Palette.ROSE)
        self.watchlist_tree.pack(fill=tk.BOTH, expand=True)

        # Right Panel: Local Price & Drift Alert Rules
        al_card = tk.Frame(
            tab,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        al_card.grid(row=0, column=1, sticky="nsew")

        tk.Label(
            al_card,
            text="🔔 Local Price & Allocation Drift Alert Rules",
            bg=Palette.BG_CARD,
            fg=Palette.BLUE,
            font=Fonts.SECTION,
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 6))

        al_form = tk.Frame(al_card, bg=Palette.BG_CARD)
        al_form.pack(fill=tk.X, pady=(0, 6))

        self.al_ticker_var = tk.StringVar()
        self.al_cond_var = tk.StringVar(value=AlertCondition.PRICE_ABOVE.value)
        self.al_thresh_var = tk.StringVar()
        self.al_note_var = tk.StringVar()

        ttk.Entry(al_form, textvariable=self.al_ticker_var, width=8).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Combobox(
            al_form,
            textvariable=self.al_cond_var,
            values=[c.value for c in AlertCondition],
            state="readonly",
            width=19,
        ).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(al_form, textvariable=self.al_thresh_var, width=10).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(al_form, textvariable=self.al_note_var, width=18).pack(
            side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True
        )
        ttk.Button(
            al_form, text="+ Add Alert", style="Primary.TButton", command=self._handle_add_alert
        ).pack(side=tk.LEFT)

        al_actions = tk.Frame(al_card, bg=Palette.BG_CARD)
        al_actions.pack(fill=tk.X, pady=(0, 4))
        ttk.Button(
            al_actions, text="Toggle Enabled", style="Secondary.TButton", command=self._handle_toggle_alert
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            al_actions, text="Delete Alert", style="Danger.TButton", command=self._handle_delete_alert
        ).pack(side=tk.LEFT)

        al_cols = ("rule_id", "ticker", "condition", "threshold", "status", "note")
        self.alerts_tree = ttk.Treeview(al_card, columns=al_cols, show="headings", selectmode="browse")
        for cid, (lbl, w, anc) in {
            "rule_id": ("ID", 42, "center"),
            "ticker": ("Ticker", 68, "w"),
            "condition": ("Condition", 145, "w"),
            "threshold": ("Threshold", 95, "e"),
            "status": ("State", 95, "center"),
            "note": ("Note", 170, "w"),
        }.items():
            self.alerts_tree.heading(cid, text=lbl)
            self.alerts_tree.column(cid, width=w, anchor=anc, stretch=(cid == "note"))

        self.alerts_tree.tag_configure("triggered", foreground=Palette.ROSE)
        self.alerts_tree.tag_configure("armed", foreground=Palette.EMERALD)
        self.alerts_tree.tag_configure("disabled", foreground=Palette.TEXT_MUTED)
        self.alerts_tree.pack(fill=tk.BOTH, expand=True)

    def _handle_add_watchlist(self) -> None:
        ticker = self.wl_ticker_var.get().strip().upper()
        if not ticker:
            messagebox.showwarning("Missing Ticker", "Enter a ticker symbol to watch.")
            return
        self._on_add_watchlist(ticker, AssetClass.from_str(self.wl_class_var.get()))
        self.wl_ticker_var.set("")

    def _handle_remove_watchlist(self) -> None:
        selected = self.watchlist_tree.selection()
        if not selected:
            return
        values = self.watchlist_tree.item(selected[0], "values")
        if values:
            self._on_remove_watchlist(str(values[0]))

    def _handle_add_alert(self) -> None:
        try:
            ticker = self.al_ticker_var.get().strip().upper()
            if not ticker:
                raise ValueError("Ticker is required for an alert rule.")
            threshold = _parse_dec_input(self.al_thresh_var.get(), "Threshold")
            rule = AlertRule(
                rule_id=None,
                ticker=ticker,
                condition=AlertCondition.from_str(self.al_cond_var.get()),
                threshold=threshold,
                enabled=True,
                note=self.al_note_var.get().strip(),
            )
            self._on_add_alert(rule)
            self.al_ticker_var.set("")
            self.al_thresh_var.set("")
            self.al_note_var.set("")
        except ValueError as exc:
            messagebox.showerror("Invalid Alert Rule", str(exc))

    def _handle_toggle_alert(self) -> None:
        selected = self.alerts_tree.selection()
        if not selected:
            return
        values = self.alerts_tree.item(selected[0], "values")
        if values:
            self._on_toggle_alert(int(values[0]))

    def _handle_delete_alert(self) -> None:
        selected = self.alerts_tree.selection()
        if not selected:
            return
        values = self.alerts_tree.item(selected[0], "values")
        if values:
            self._on_delete_alert(int(values[0]))

    # ==================================================================
    # Tab 4: Realized Gains (FIFO) & Tax Lots
    # ==================================================================
    def _build_realized_fifo_tab(self) -> None:
        tab = tk.Frame(self, bg=Palette.BG_CANVAS, padx=6, pady=6)
        self.add(tab, text="🧾 Realized Gains (FIFO) & Tax Lots")

        header = tk.Frame(
            tab,
            bg=Palette.BG_CARD,
            highlightbackground=Palette.BORDER,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        header.pack(fill=tk.X, pady=(0, 6))

        self.fifo_summary_lbl = tk.Label(
            header,
            text="Cumulative FIFO Realized Gains: $0.00 across 0 closed tax lots",
            bg=Palette.BG_CARD,
            fg=Palette.TEXT_PRIMARY,
            font=Fonts.SECTION,
            anchor="w",
        )
        self.fifo_summary_lbl.pack(fill=tk.X)

        tree_wrap = tk.Frame(tab, bg=Palette.BG_CARD)
        tree_wrap.pack(fill=tk.BOTH, expand=True)

        cols = (
            "sell_date",
            "ticker",
            "asset_class",
            "qty_sold",
            "buy_date",
            "cost_unit",
            "proc_unit",
            "cost_basis",
            "proceeds",
            "realized_pnl",
        )
        self.fifo_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", selectmode="browse")
        for cid, (lbl, w, anc) in {
            "sell_date": ("Sell Date", 95, "center"),
            "ticker": ("Ticker", 72, "w"),
            "asset_class": ("Class", 82, "w"),
            "qty_sold": ("Qty Sold", 105, "e"),
            "buy_date": ("Buy Date", 95, "center"),
            "cost_unit": ("Cost/Unit", 100, "e"),
            "proc_unit": ("Proceeds/Unit", 105, "e"),
            "cost_basis": ("Cost Basis", 110, "e"),
            "proceeds": ("Proceeds", 110, "e"),
            "realized_pnl": ("Realized P&L", 115, "e"),
        }.items():
            self.fifo_tree.heading(cid, text=lbl)
            self.fifo_tree.column(cid, width=w, anchor=anc, stretch=True)

        self.fifo_tree.tag_configure("gain", foreground=Palette.EMERALD)
        self.fifo_tree.tag_configure("loss", foreground=Palette.ROSE)

        fifo_scroll = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.fifo_tree.yview)
        self.fifo_tree.configure(yscrollcommand=fifo_scroll.set)
        self.fifo_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        fifo_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    # ==================================================================
    # Data Refresh Methods
    # ==================================================================
    def refresh_all(
        self,
        summary: PortfolioSummary,
        transactions: list[Transaction],
        watchlist: list[dict[str, str]],
        quotes: dict[str, QuoteSnapshot],
        alert_rules: list[AlertRule],
        triggered_alerts: list[TriggeredAlert],
    ) -> None:
        """Refresh all 4 tabs with latest computed data."""
        self._latest_summary = summary
        self._latest_transactions = transactions

        # Keep ticker -> asset_class lookup fresh for manual overrides
        self._ticker_class_map.clear()
        for h in summary.holdings:
            self._ticker_class_map[h.ticker] = h.asset_class
        for w in watchlist:
            self._ticker_class_map[w["ticker"]] = AssetClass.from_str(w["asset_class"])

        all_tickers = sorted(self._ticker_class_map.keys())
        self.override_ticker_cb.configure(values=all_tickers)
        if all_tickers and not self.override_ticker_var.get():
            self.override_ticker_var.set(all_tickers[0])

        self._render_holdings_rows()
        self._render_transaction_rows()
        self._render_watchlist_rows(watchlist, quotes)
        self._render_alert_rows(alert_rules, triggered_alerts)
        self._render_fifo_rows(summary)

    def _render_holdings_rows(self) -> None:
        self.holdings_tree.delete(*self.holdings_tree.get_children())
        if self._latest_summary is None:
            return
        selected_filter = self.class_filter_var.get()
        for h in self._latest_summary.holdings:
            if selected_filter != "All" and h.asset_class.value != selected_filter:
                continue
            tag = "gain" if h.unrealized_pnl > Decimal("0") else ("loss" if h.unrealized_pnl < Decimal("0") else "flat")
            self.holdings_tree.insert(
                "",
                tk.END,
                values=(
                    h.ticker,
                    h.asset_class.value,
                    format_qty(h.quantity),
                    format_usd(h.avg_cost_basis),
                    format_usd(h.current_price),
                    format_pct(h.change_24h_pct),
                    format_usd(h.market_value),
                    format_signed_usd(h.unrealized_pnl),
                    format_pct(h.unrealized_pnl_pct),
                    format_pct(h.allocation_pct, signed=False),
                    h.quote_source,
                ),
                tags=(tag,),
            )

    def _render_transaction_rows(self) -> None:
        self.tx_tree.delete(*self.tx_tree.get_children())
        query = self.tx_search_var.get().strip().lower()
        for tx in reversed(self._latest_transactions):
            haystack = f"{tx.ticker} {tx.asset_class.value} {tx.tx_type.value} {tx.notes}".lower()
            if query and query not in haystack:
                continue
            if tx.tx_type == TxType.BUY:
                tag = "buy"
            elif tx.tx_type == TxType.SELL:
                tag = "sell"
            elif tx.tx_type in (TxType.DIVIDEND, TxType.STAKING):
                tag = "yield"
            else:
                tag = "transfer"

            self.tx_tree.insert(
                "",
                tk.END,
                values=(
                    tx.tx_id,
                    tx.tx_date,
                    tx.ticker,
                    tx.asset_class.value,
                    tx.tx_type.value,
                    format_qty(tx.quantity),
                    format_usd(tx.unit_price),
                    format_usd(tx.fee),
                    format_usd(tx.gross_amount),
                    tx.notes,
                ),
                tags=(tag,),
            )

    def _render_watchlist_rows(
        self, watchlist: list[dict[str, str]], quotes: dict[str, QuoteSnapshot]
    ) -> None:
        self.watchlist_tree.delete(*self.watchlist_tree.get_children())
        for item in watchlist:
            ticker = item["ticker"]
            q = quotes.get(ticker)
            if q is not None:
                price_txt = format_usd(q.price)
                chg_txt = format_pct(q.change_24h_pct)
                src_txt = q.source
                tag = "gain" if q.change_24h_pct >= Decimal("0") else "loss"
            else:
                price_txt = "—"
                chg_txt = "—"
                src_txt = "none"
                tag = "gain"
            self.watchlist_tree.insert(
                "",
                tk.END,
                values=(ticker, item["asset_class"], price_txt, chg_txt, src_txt),
                tags=(tag,),
            )

    def _render_alert_rows(
        self, rules: list[AlertRule], triggered: list[TriggeredAlert]
    ) -> None:
        self.alerts_tree.delete(*self.alerts_tree.get_children())
        triggered_ids = {t.rule.rule_id for t in triggered}
        for rule in rules:
            if not rule.enabled:
                state_txt = "PAUSED"
                tag = "disabled"
            elif rule.rule_id in triggered_ids:
                state_txt = "🚨 TRIGGERED"
                tag = "triggered"
            else:
                state_txt = "ARMED"
                tag = "armed"

            thresh_txt = (
                format_pct(rule.threshold, signed=False)
                if rule.condition == AlertCondition.ALLOCATION_OVER_PCT
                else format_usd(rule.threshold)
            )
            self.alerts_tree.insert(
                "",
                tk.END,
                values=(
                    rule.rule_id,
                    rule.ticker,
                    rule.condition.value,
                    thresh_txt,
                    state_txt,
                    rule.note,
                ),
                tags=(tag,),
            )

    def _render_fifo_rows(self, summary: PortfolioSummary) -> None:
        self.fifo_tree.delete(*self.fifo_tree.get_children())
        count = len(summary.realized_sales)
        color = Palette.EMERALD if summary.total_realized_pnl >= Decimal("0") else Palette.ROSE
        self.fifo_summary_lbl.configure(
            text=(
                f"Cumulative FIFO Realized Gains: {format_signed_usd(summary.total_realized_pnl)} "
                f"across {count} closed tax lot{'s' if count != 1 else ''}"
            ),
            fg=color,
        )
        for s in summary.realized_sales:
            tag = "gain" if s.realized_pnl >= Decimal("0") else "loss"
            self.fifo_tree.insert(
                "",
                tk.END,
                values=(
                    s.sell_date,
                    s.ticker,
                    s.asset_class.value,
                    format_qty(s.quantity_sold),
                    s.buy_date,
                    format_usd(s.cost_basis_per_unit),
                    format_usd(s.proceeds_per_unit),
                    format_usd(s.total_cost_basis),
                    format_usd(s.total_proceeds),
                    format_signed_usd(s.realized_pnl),
                ),
                tags=(tag,),
            )
