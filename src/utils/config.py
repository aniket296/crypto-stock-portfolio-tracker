"""Configuration loader, local studio directory manager, and exact Decimal formatters."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

USD_QUANT = Decimal("0.01")
QTY_QUANT = Decimal("0.00000001")
PCT_QUANT = Decimal("0.01")


def _parse_decimal(val: Decimal | str | int) -> Decimal:
    """Safely convert numeric inputs into Decimal."""
    if isinstance(val, Decimal):
        return val
    if isinstance(val, int):
        return Decimal(val)
    if isinstance(val, float):
        return Decimal(str(val))
    cleaned = str(val).strip().replace(",", "").replace("$", "").replace("%", "")
    if not cleaned:
        return Decimal("0")
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value: {val!r}") from exc


def quantize_usd(val: Decimal | str | int) -> Decimal:
    """Quantize a USD monetary value to 2 decimal places using ROUND_HALF_UP."""
    return _parse_decimal(val).quantize(USD_QUANT, rounding=ROUND_HALF_UP)


def quantize_qty(val: Decimal | str | int) -> Decimal:
    """Quantize an asset quantity to 8 decimal places using ROUND_HALF_UP."""
    return _parse_decimal(val).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def format_qty(val: Decimal | str | int) -> str:
    """Format an asset quantity cleanly, stripping unnecessary trailing fractional zeros."""
    q = quantize_qty(val)
    if q == Decimal("0"):
        return "0"
    text = f"{q:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def format_usd(amount: Decimal | str | int) -> str:
    """Format a USD amount with thousands separators (e.g., '$42,850.25', '-$310.40')."""
    q = quantize_usd(amount)
    if q < Decimal("0"):
        return f"-${abs(q):,.2f}"
    return f"${q:,.2f}"


def format_signed_usd(amount: Decimal | str | int) -> str:
    """Format a USD delta with explicit '+' or '-' sign (e.g., '+$1,250.00', '-$310.40')."""
    q = quantize_usd(amount)
    if q > Decimal("0"):
        return f"+${q:,.2f}"
    if q < Decimal("0"):
        return f"-${abs(q):,.2f}"
    return "$0.00"


def format_pct(pct: Decimal | str | int, signed: bool = True) -> str:
    """Format a percentage with 2 decimal places (e.g., '+14.25%', '-3.10%')."""
    q = _parse_decimal(pct).quantize(PCT_QUANT, rounding=ROUND_HALF_UP)
    if signed:
        if q > Decimal("0"):
            return f"+{q:.2f}%"
        if q < Decimal("0"):
            return f"-{abs(q):.2f}%"
        return "0.00%"
    return f"{q:.2f}%"


def get_project_root() -> Path:
    """Return the project root or PyInstaller extraction directory."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent.parent


def get_resource_path(relative_path: str) -> Path:
    """Resolve an asset path across development runs and PyInstaller builds."""
    return get_project_root() / relative_path


def get_studio_dir(base_dir: Optional[Path] = None) -> Path:
    """Return and ensure the local user studio data directory (~/.local_portfolio_tracker/)."""
    studio = base_dir if base_dir is not None else (Path.home() / ".local_portfolio_tracker")
    studio.mkdir(parents=True, exist_ok=True)
    return studio


@dataclass(frozen=True)
class AppConfig:
    """Resolved runtime configuration loaded from .env and environment variables."""

    log_level: str
    quote_timeout_sec: int
    offline_mode_default: bool
    coingecko_demo_api_key: str
    studio_dir: Path
    db_path: Path
    log_path: Path


def load_config(env_path: Optional[Path] = None, studio_dir: Optional[Path] = None) -> AppConfig:
    """Load .env configuration and prepare the local ~/.local_portfolio_tracker/ directory."""
    if env_path is not None and env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)
    else:
        default_env = get_project_root() / ".env"
        if default_env.exists():
            load_dotenv(dotenv_path=default_env, override=False)

    log_level = os.getenv("APP_LOG_LEVEL", "INFO").strip().upper() or "INFO"

    raw_timeout = os.getenv("QUOTE_TIMEOUT_SEC", "8").strip()
    try:
        quote_timeout_sec = max(2, min(60, int(raw_timeout)))
    except ValueError:
        quote_timeout_sec = 8

    offline_mode_default = os.getenv("OFFLINE_MODE_DEFAULT", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    coingecko_demo_api_key = os.getenv("COINGECKO_DEMO_API_KEY", "").strip()
    db_filename = os.getenv("PORTFOLIO_DB_FILENAME", "portfolio.db").strip() or "portfolio.db"

    resolved_studio = get_studio_dir(studio_dir)
    return AppConfig(
        log_level=log_level,
        quote_timeout_sec=quote_timeout_sec,
        offline_mode_default=offline_mode_default,
        coingecko_demo_api_key=coingecko_demo_api_key,
        studio_dir=resolved_studio,
        db_path=resolved_studio / db_filename,
        log_path=resolved_studio / "app.log",
    )
