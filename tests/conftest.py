"""Shared pytest fixtures providing isolated SQLite portfolio vault and core services."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from src.core.alert_engine import LocalAlertEngine
from src.core.portfolio_db import PortfolioDatabase
from src.core.portfolio_engine import PortfolioEngine
from src.core.price_fetcher import AnonymousQuoteFetcher


@pytest.fixture()
def portfolio_db(tmp_path: Path) -> Iterator[PortfolioDatabase]:
    """Create an isolated temporary SQLite database and close cleanly after the test."""
    db = PortfolioDatabase(tmp_path / "test_portfolio.db")
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def portfolio_engine(portfolio_db: PortfolioDatabase) -> PortfolioEngine:
    return PortfolioEngine(portfolio_db)


@pytest.fixture()
def quote_fetcher(portfolio_db: PortfolioDatabase) -> AnonymousQuoteFetcher:
    return AnonymousQuoteFetcher(portfolio_db, timeout_sec=5)


@pytest.fixture()
def alert_engine() -> LocalAlertEngine:
    return LocalAlertEngine()
