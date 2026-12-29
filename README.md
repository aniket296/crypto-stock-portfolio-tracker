<div align="center">

# 📊 Cryptocurrency & Stock Portfolio Local Tracker

**A privacy-hardened Windows desktop investment ticker and FIFO portfolio ledger — keeping your holdings, cost bases, and transaction logs strictly inside a local SQLite vault.**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0A0E1A?style=for-the-badge&logo=windows&logoColor=60A5FA)](https://github.com/aniket296/crypto-stock-portfolio-tracker)
[![Python](https://img.shields.io/badge/Python-3.11%2B-131A2E?style=for-the-badge&logo=python&logoColor=F59E0B)](https://www.python.org/)
[![Vault](https://img.shields.io/badge/Storage-Local%20SQLite%20WAL-131A2E?style=for-the-badge&logo=sqlite&logoColor=10B981)](#key-features)
[![Accounting](https://img.shields.io/badge/Accounting-Exact%20Decimal%20FIFO-10B981?style=for-the-badge&logoColor=0A0E1A)](#key-features)
[![Quotes](https://img.shields.io/badge/Quotes-Anonymous%20Public%20%2B%20Offline%20Cache-F59E0B?style=for-the-badge&logoColor=0A0E1A)](#privacy-architecture)
[![Privacy](https://img.shields.io/badge/Telemetry-Zero%20Wallet%2FBrokerage%20Linking-60A5FA?style=for-the-badge&logoColor=0A0E1A)](#privacy-architecture)
[![Packaging](https://img.shields.io/badge/Dist-PyInstaller%20%26%20Inno%20Setup-233052?style=for-the-badge&logoColor=F8FAFC)](#quickstart-guide)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=for-the-badge)](LICENSE)

</div>

---

## 🎯 Why This Exists (Real-World Impact)

Most modern portfolio trackers require connecting brokerage accounts via OAuth aggregators, pasting exchange API keys, or linking public blockchain wallet addresses into cloud databases—exposing your net worth, tax lots, and trading activity to third-party servers and potential data breaches.

**Cryptocurrency & Stock Portfolio Local Tracker** solves this by decoupling **your private ledger** from **public market prices**:
- **Zero Cloud Sync, Zero Account Linking:** Every trade, cost basis, watchlist item, and alert rule lives exclusively in `~/.local_portfolio_tracker/portfolio.db` on your Windows machine.
- **Anonymous Ticker-Only Price Lookups:** Outbound requests only ask for public ticker prices (e.g., `bitcoin`, `AAPL`)—never wallet addresses, exchange keys, or how many shares/coins you hold.
- **Air-Gapped Offline Cache Mode:** Toggle **🛡️ Offline Cache Mode** at any time to hard-block all outbound HTTP traffic and operate purely on locally cached SQLite quotes and manual price overrides.
- **Exact `Decimal` Tax-Lot Accounting:** Avoids IEEE-754 floating-point rounding drift across 8-decimal fractional crypto quantities (`0.00012500 BTC`) and multi-lot FIFO capital gains.

---

## ✨ Key Features

| Capability | Details |
| :--- | :--- |
| **ACID Local SQLite Vault** | Stores transactions (`BUY`, `SELL`, `TRANSFER_IN`, `TRANSFER_OUT`, `DIVIDEND`, `STAKING`), cached quotes, watchlist, alerts, and settings using `WAL` mode, `PRAGMA foreign_keys = ON`, and canonical `Decimal` text columns. |
| **Exact `Decimal` FIFO & Avg-Cost Engine** | Chronologically replays every trade per ticker to compute weighted average cost basis, lot-by-lot **FIFO** realized capital gains/losses (factoring in buy & sell fees), passive dividend/staking yield, unrealized P&L (`$` & `%`), 24h portfolio delta, and oversell protection. |
| **Dual-Source Anonymous Quote Fetcher** | Bulk crypto quotes via CoinGecko `/api/v3/simple/price` (with optional `COINGECKO_DEMO_API_KEY`) and stock/ETF quotes via Yahoo Finance v8 chart API. Automatically caches every quote locally, falls back gracefully on HTTP/network errors, and supports manual price overrides. |
| **Watchlist & On-Device Alert Engine** | Evaluates `Price Above (>=)`, `Price Below (<=)`, and `Allocation Over (%)` rules locally without push servers, surfacing a high-visibility Rose-Crimson alert banner when thresholds breach. |
| **Pure-Tkinter Midnight-Indigo Studio** | High-DPI Windows 10/11 desktop UI (`#0A0E1A` Midnight-Indigo canvas, `#10B981` Electric Emerald gains, `#F59E0B` Warm Amber crypto accents, `#F43F5E` Rose-Crimson losses) with responsive `tk.Canvas` **Asset Class Allocation** and **Per-Holding Unrealized P&L** charts. |
| **Trade CSV Importer & Tax/Holdings Exporters** | Imports standard broker/exchange CSV logs (`Date, Ticker, Asset_Class, Side, Quantity, Price, Fee, Notes`) and exports **Holdings Summary CSV**, **Realized Capital Gains (FIFO) CSV**, and **Full Portfolio Snapshot JSON**. |
| **One-Click Demo Portfolio Seeder** | Instantly populates a realistic mixed portfolio (`AAPL`, `NVDA`, `VOO`, `BTC`, `ETH`, `SOL`, `USDC`) with multi-lot buys, partial FIFO sells, dividend/staking yield, cached quotes, watchlist tickers, and sample alert rules. |

---

## 🏗️ Visual Architecture & Directory Tree

```text
crypto-stock-portfolio-tracker/
├── .env.example                        # Isolated runtime defaults (timeout, offline mode, optional CoinGecko demo key)
├── pyproject.toml                      # Project metadata, Python >=3.11, pytest & PyInstaller dev dependencies
├── requirements.txt                    # Minimal runtime deps: Pillow + python-dotenv
├── run_local.bat                       # One-click Windows local source launcher (auto-creates .venv)
├── build_windows.spec                  # PyInstaller standalone .exe specification
├── assets/
│   └── app_icon.ico                    # Multi-resolution (16/32/48/256px) programmatic shield & candlestick icon
├── installer/
│   └── setup.iss                       # Inno Setup 6 Windows installer script (LZMA2/ultra64)
├── scripts/
│   ├── generate_icon.py                # Pillow programmatic icon generator
│   ├── build_exe.bat                   # Runs pytest -> icon gen -> PyInstaller standalone .exe
│   └── build_installer.bat             # Runs build_exe.bat -> compiles Inno Setup installer (with graceful fallback)
├── src/
│   ├── main.py                         # Windows High-DPI entrypoint
│   ├── models/
│   │   └── portfolio_models.py         # Strongly-typed Decimal dataclasses & Enums
│   ├── utils/
│   │   ├── config.py                   # .env loader, ~/.local_portfolio_tracker/ manager, Decimal USD/Qty formatters
│   │   └── logger.py                   # Rotating file logger + thread-safe GUI status queue handler
│   ├── core/
│   │   ├── portfolio_db.py             # Thread-safe ACID SQLite vault (WAL mode)
│   │   ├── portfolio_engine.py         # Exact Decimal FIFO & average-cost replay engine + oversell guard
│   │   ├── price_fetcher.py            # Anonymous CoinGecko + Yahoo quote fetcher & offline cache
│   │   ├── alert_engine.py             # On-device price & concentration drift alert evaluator
│   │   ├── demo_seeder.py              # Mixed Crypto & Stock demo portfolio generator
│   │   └── report_exporter.py          # Trade CSV importer + Holdings CSV, FIFO Gains CSV & JSON exporters
│   └── gui/
│       ├── styles.py                   # Deep Midnight-Indigo & Electric Emerald-Amber TTK theme
│       ├── app.py                      # Main studio controller, background quote worker & alert banner
│       └── components/
│           ├── toolbar.py              # Market Data, Offline Cache Mode toggle & Export controls
│           ├── kpi_strip.py            # 5 elevated portfolio KPI cards
│           ├── portfolio_charts.py     # Native tk.Canvas Allocation & Diverging Unrealized P&L charts
│           └── workspace_tabs.py       # 4-tab notebook (Holdings, Trade Log, Watchlist/Alerts, FIFO Tax Lots)
└── tests/
    ├── conftest.py                     # Isolated temporary SQLite test fixtures
    ├── test_portfolio_db_and_engine.py # FIFO lots, fees, fractional Decimal precision, oversell guard
    ├── test_price_fetcher_and_alerts.py# CoinGecko/Yahoo parsing, offline isolation, cache fallback, alerts
    └── test_exports_and_demo.py        # Demo seeder, trade CSV import, Holdings/FIFO CSV & JSON exports
```

---

## 🔒 Privacy Architecture

```text
[ Local Windows Machine ]                          [ Public Market APIs ]
┌─────────────────────────────────────────┐        ┌──────────────────────────────┐
│ ~/.local_portfolio_tracker/portfolio.db │        │ CoinGecko /simple/price      │
│  • Transactions & FIFO Tax Lots         │  ONLY  │ Yahoo Finance v8 /chart      │
│  • Exact Quantities & Cost Basis        │ ─────► │                              │
│  • Watchlist & Local Alert Rules        │ Tickers│ Zero wallet addresses        │
│  • Local Quote Cache (Offline Ready)    │ ◄───── │ Zero brokerage credentials   │
└─────────────────────────────────────────┘ Quotes │ Zero position quantities     │
                                                   └──────────────────────────────┘
```

---

## 🚀 Quickstart Guide

### Option 1: Windows Installer (Recommended for End Users)
1. Download `CryptoStockPortfolioTracker_Setup.exe` from **GitHub Releases**.
2. Run the installer to install into your user directory with Start Menu and optional Desktop shortcuts.
3. Launch **Cryptocurrency & Stock Portfolio Local Tracker** and click **✨ Seed Demo Portfolio** to explore immediately, or record your own trades in **📒 Transaction Log & Trade Entry**.

### Option 2: One-Click Local Source Launcher (`run_local.bat`)
Clone the repository and double-click `run_local.bat` (or run it from Command Prompt / PowerShell):
```bat
git clone https://github.com/aniket296/crypto-stock-portfolio-tracker.git
cd crypto-stock-portfolio-tracker
run_local.bat
```
`run_local.bat` automatically creates `.venv`, installs `requirements.txt`, ensures `assets\app_icon.ico` exists, and launches the studio.

### Option 3: Developer Terminal Setup
```powershell
git clone https://github.com/aniket296/crypto-stock-portfolio-tracker.git
cd crypto-stock-portfolio-tracker
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m src.main
```

### Option 4: Rebuilding the Standalone `.exe` & Windows Installer
Build the standalone `dist\CryptoStockPortfolioTracker.exe` (runs `pytest` first):
```bat
scripts\build_exe.bat
```
Build both the standalone `.exe` and the Inno Setup 6 Windows installer (`dist_installer\CryptoStockPortfolioTracker_Setup.exe`):
```bat
scripts\build_installer.bat
```
*(If Inno Setup 6 is not installed, `build_installer.bat` exits gracefully after building `dist\CryptoStockPortfolioTracker.exe` and prints the official Inno Setup download link.)*

---

## 🛠️ Tech Stack & Testing

| Layer | Technology |
| :--- | :--- |
| **Language & Runtime** | Python 3.11+ (`sqlite3`, `decimal`, `urllib.request`, `csv`, `json`, `threading`, `queue`, `collections`) |
| **Desktop GUI** | Native `tkinter` / `ttk` (`clam` theme), Windows High-DPI (`SetProcessDpiAwareness`), native `tk.Canvas` charts |
| **Imaging & Config** | `Pillow` (multi-resolution `.ico` generator), `python-dotenv` |
| **Packaging** | `PyInstaller` (`CryptoStockPortfolioTracker.exe`) & `Inno Setup 6` (`CryptoStockPortfolioTracker_Setup.exe`) |
| **Automated Testing** | `pytest` |

Run the full automated unit test suite:
```powershell
pytest -v
```
