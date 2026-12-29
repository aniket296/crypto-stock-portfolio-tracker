"""Deep Midnight-Indigo & Electric Emerald-Amber TTK studio theme and typography tokens."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class Palette:
    """Bespoke Deep Midnight-Indigo & Electric Emerald-Amber color palette."""

    BG_CANVAS = "#0A0E1A"
    BG_CARD = "#131A2E"
    BG_ELEVATED = "#1A233D"
    BG_INPUT = "#0E1426"
    BORDER = "#233052"

    EMERALD = "#10B981"
    EMERALD_HOVER = "#059669"
    AMBER = "#F59E0B"
    AMBER_HOVER = "#D97706"
    BLUE = "#60A5FA"
    BLUE_HOVER = "#3B82F6"
    ROSE = "#F43F5E"
    ROSE_BG = "#2D1220"
    ETF_TEAL = "#34D399"
    STABLE_VIOLET = "#A78BFA"

    TEXT_PRIMARY = "#F8FAFC"
    TEXT_MUTED = "#94A3B8"
    TEXT_DARK = "#0A0E1A"


class Fonts:
    """Segoe UI and Consolas monospace typography tokens."""

    TITLE = ("Segoe UI", 13, "bold")
    SUBTITLE = ("Segoe UI", 9)
    SECTION = ("Segoe UI", 10, "bold")
    BODY = ("Segoe UI", 9)
    BODY_BOLD = ("Segoe UI", 9, "bold")
    SMALL = ("Segoe UI", 8)
    KPI_VALUE = ("Consolas", 15, "bold")
    KPI_SUB = ("Consolas", 9, "bold")
    MONO = ("Consolas", 9)
    MONO_BOLD = ("Consolas", 9, "bold")


def apply_studio_theme(root: tk.Tk) -> ttk.Style:
    """Configure ttk.Style('clam') with the Midnight-Indigo & Electric Emerald-Amber theme."""
    root.configure(bg=Palette.BG_CANVAS)

    style = ttk.Style(root)
    style.theme_use("clam")

    # Base frames & labels
    style.configure("TFrame", background=Palette.BG_CANVAS)
    style.configure("Card.TFrame", background=Palette.BG_CARD)
    style.configure("Toolbar.TFrame", background=Palette.BG_CARD)
    style.configure("Input.TFrame", background=Palette.BG_ELEVATED)

    style.configure(
        "TLabel",
        background=Palette.BG_CANVAS,
        foreground=Palette.TEXT_PRIMARY,
        font=Fonts.BODY,
    )
    style.configure(
        "Card.TLabel",
        background=Palette.BG_CARD,
        foreground=Palette.TEXT_PRIMARY,
        font=Fonts.BODY,
    )
    style.configure(
        "Muted.TLabel",
        background=Palette.BG_CARD,
        foreground=Palette.TEXT_MUTED,
        font=Fonts.SMALL,
    )
    style.configure(
        "Section.TLabel",
        background=Palette.BG_CARD,
        foreground=Palette.TEXT_PRIMARY,
        font=Fonts.SECTION,
    )

    # Buttons
    style.configure(
        "Primary.TButton",
        background=Palette.EMERALD,
        foreground=Palette.TEXT_DARK,
        font=Fonts.BODY_BOLD,
        padding=(10, 5),
        borderwidth=0,
    )
    style.map(
        "Primary.TButton",
        background=[("active", Palette.EMERALD_HOVER), ("disabled", Palette.BORDER)],
        foreground=[("disabled", Palette.TEXT_MUTED)],
    )

    style.configure(
        "Amber.TButton",
        background=Palette.AMBER,
        foreground=Palette.TEXT_DARK,
        font=Fonts.BODY_BOLD,
        padding=(10, 5),
        borderwidth=0,
    )
    style.map(
        "Amber.TButton",
        background=[("active", Palette.AMBER_HOVER), ("disabled", Palette.BORDER)],
    )

    style.configure(
        "Secondary.TButton",
        background=Palette.BG_ELEVATED,
        foreground=Palette.TEXT_PRIMARY,
        font=Fonts.BODY,
        padding=(9, 5),
        borderwidth=1,
        bordercolor=Palette.BORDER,
    )
    style.map(
        "Secondary.TButton",
        background=[("active", Palette.BORDER)],
        foreground=[("active", Palette.TEXT_PRIMARY)],
    )

    style.configure(
        "Danger.TButton",
        background=Palette.ROSE,
        foreground=Palette.TEXT_PRIMARY,
        font=Fonts.BODY_BOLD,
        padding=(9, 5),
        borderwidth=0,
    )
    style.map(
        "Danger.TButton",
        background=[("active", "#E11D48")],
    )

    # Checkbutton
    style.configure(
        "Studio.TCheckbutton",
        background=Palette.BG_CARD,
        foreground=Palette.TEXT_PRIMARY,
        font=Fonts.BODY_BOLD,
        indicatorbackground=Palette.BG_INPUT,
        indicatorforeground=Palette.AMBER,
    )
    style.map(
        "Studio.TCheckbutton",
        background=[("active", Palette.BG_CARD)],
        foreground=[("active", Palette.AMBER)],
    )

    # Entry & Combobox
    style.configure(
        "TEntry",
        fieldbackground=Palette.BG_INPUT,
        foreground=Palette.TEXT_PRIMARY,
        insertcolor=Palette.TEXT_PRIMARY,
        bordercolor=Palette.BORDER,
        lightcolor=Palette.BORDER,
        darkcolor=Palette.BORDER,
        padding=(5, 3),
    )
    style.configure(
        "TCombobox",
        fieldbackground=Palette.BG_INPUT,
        background=Palette.BG_ELEVATED,
        foreground=Palette.TEXT_PRIMARY,
        arrowcolor=Palette.TEXT_PRIMARY,
        bordercolor=Palette.BORDER,
        padding=(4, 3),
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", Palette.BG_INPUT)],
        foreground=[("readonly", Palette.TEXT_PRIMARY)],
        selectbackground=[("readonly", Palette.BG_ELEVATED)],
        selectforeground=[("readonly", Palette.TEXT_PRIMARY)],
    )

    # Notebook
    style.configure(
        "TNotebook",
        background=Palette.BG_CANVAS,
        borderwidth=0,
        tabmargins=(2, 4, 2, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=Palette.BG_CARD,
        foreground=Palette.TEXT_MUTED,
        font=Fonts.BODY_BOLD,
        padding=(12, 6),
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", Palette.BG_ELEVATED), ("active", Palette.BORDER)],
        foreground=[("selected", Palette.EMERALD), ("active", Palette.TEXT_PRIMARY)],
    )

    # Treeview
    style.configure(
        "Treeview",
        background=Palette.BG_CARD,
        fieldbackground=Palette.BG_CARD,
        foreground=Palette.TEXT_PRIMARY,
        font=Fonts.MONO,
        rowheight=26,
        borderwidth=0,
    )
    style.configure(
        "Treeview.Heading",
        background=Palette.BG_ELEVATED,
        foreground=Palette.BLUE,
        font=Fonts.BODY_BOLD,
        relief="flat",
        padding=(6, 5),
    )
    style.map(
        "Treeview",
        background=[("selected", Palette.BORDER)],
        foreground=[("selected", Palette.TEXT_PRIMARY)],
    )
    style.map(
        "Treeview.Heading",
        background=[("active", Palette.BORDER)],
    )

    # Scrollbar
    style.configure(
        "Vertical.TScrollbar",
        background=Palette.BG_ELEVATED,
        troughcolor=Palette.BG_CANVAS,
        bordercolor=Palette.BG_CANVAS,
        arrowcolor=Palette.TEXT_MUTED,
    )

    return style
