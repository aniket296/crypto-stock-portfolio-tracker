"""Application entrypoint with Windows High-DPI awareness."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk

from src.gui.app import PortfolioTrackerApp


def enable_windows_dpi_awareness() -> None:
    """Enable per-monitor / system DPI awareness on Windows 10/11 for crisp rendering."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    """Launch the Cryptocurrency & Stock Portfolio Local Tracker desktop studio."""
    enable_windows_dpi_awareness()
    root = tk.Tk()
    PortfolioTrackerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
