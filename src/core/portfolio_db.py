"""ACID SQLite portfolio vault storing transactions, cached quotes, watchlist, alerts, and settings."""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    AssetClass,
    QuoteSnapshot,
    Transaction,
    TxType,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class PortfolioDatabase:
    """Thread-safe local SQLite storage engine using WAL mode and canonical Decimal strings."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        self._conn.row_factory = sqlite3.Row
        self._configure_pragmas()
        self._init_schema()

    def _configure_pragmas(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA synchronous = NORMAL;")

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS transactions (
                    tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tx_date TEXT NOT NULL,
                    ticker TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    tx_type TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    unit_price TEXT NOT NULL,
                    fee TEXT NOT NULL DEFAULT '0.00',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_tx_ticker_date
                    ON transactions (ticker, tx_date, tx_id);

                CREATE INDEX IF NOT EXISTS idx_tx_date
                    ON transactions (tx_date, tx_id);

                CREATE TABLE IF NOT EXISTS quotes_cache (
                    ticker TEXT PRIMARY KEY,
                    asset_class TEXT NOT NULL,
                    price TEXT NOT NULL,
                    change_24h_pct TEXT NOT NULL DEFAULT '0.00',
                    source TEXT NOT NULL DEFAULT 'cache',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS watchlist (
                    ticker TEXT PRIMARY KEY,
                    asset_class TEXT NOT NULL,
                    added_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alert_rules (
                    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    condition TEXT NOT NULL,
                    threshold TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    note TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                COMMIT;
                """
            )

    # ------------------------------------------------------------------
    # Transactions CRUD
    # ------------------------------------------------------------------
    def insert_transaction(self, tx: Transaction) -> Transaction:
        """Atomically insert a transaction and return the persisted instance with tx_id."""
        created_at = tx.created_at or _utc_now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO transactions
                        (tx_date, ticker, asset_class, tx_type, quantity, unit_price, fee, notes, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tx.tx_date,
                        tx.ticker.strip().upper(),
                        tx.asset_class.value,
                        tx.tx_type.value,
                        str(tx.quantity),
                        str(tx.unit_price),
                        str(tx.fee),
                        tx.notes,
                        created_at,
                    ),
                )
                tx_id = int(cur.lastrowid)
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

        return Transaction(
            tx_id=tx_id,
            tx_date=tx.tx_date,
            ticker=tx.ticker,
            asset_class=tx.asset_class,
            tx_type=tx.tx_type,
            quantity=tx.quantity,
            unit_price=tx.unit_price,
            fee=tx.fee,
            notes=tx.notes,
            created_at=created_at,
        )

    def list_transactions(
        self,
        ticker: Optional[str] = None,
        as_of_date: Optional[str] = None,
        descending: bool = False,
    ) -> list[Transaction]:
        """List transactions ordered chronologically (or reverse-chronologically)."""
        clauses: list[str] = []
        params: list[str] = []
        if ticker:
            clauses.append("ticker = ?")
            params.append(ticker.strip().upper())
        if as_of_date:
            clauses.append("tx_date <= ?")
            params.append(as_of_date)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order_dir = "DESC" if descending else "ASC"
        sql = f"""
            SELECT tx_id, tx_date, ticker, asset_class, tx_type,
                   quantity, unit_price, fee, notes, created_at
            FROM transactions
            {where_sql}
            ORDER BY tx_date {order_dir}, tx_id {order_dir}
        """
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()

        return [
            Transaction(
                tx_id=int(row["tx_id"]),
                tx_date=row["tx_date"],
                ticker=row["ticker"],
                asset_class=AssetClass.from_str(row["asset_class"]),
                tx_type=TxType.from_str(row["tx_type"]),
                quantity=Decimal(row["quantity"]),
                unit_price=Decimal(row["unit_price"]),
                fee=Decimal(row["fee"]),
                notes=row["notes"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def delete_transaction(self, tx_id: int) -> bool:
        """Delete a transaction by ID. Returns True if a row was deleted."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                cur = self._conn.execute("DELETE FROM transactions WHERE tx_id = ?", (tx_id,))
                deleted = cur.rowcount > 0
                self._conn.execute("COMMIT;")
                return deleted
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    # ------------------------------------------------------------------
    # Quotes Cache CRUD
    # ------------------------------------------------------------------
    def upsert_quote(self, quote: QuoteSnapshot) -> QuoteSnapshot:
        """Insert or update a cached market quote for a ticker."""
        updated_at = quote.updated_at or _utc_now_iso()
        ticker = quote.ticker.strip().upper()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                self._conn.execute(
                    """
                    INSERT INTO quotes_cache (ticker, asset_class, price, change_24h_pct, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(ticker) DO UPDATE SET
                        asset_class = excluded.asset_class,
                        price = excluded.price,
                        change_24h_pct = excluded.change_24h_pct,
                        source = excluded.source,
                        updated_at = excluded.updated_at
                    """,
                    (
                        ticker,
                        quote.asset_class.value,
                        str(quote.price),
                        str(quote.change_24h_pct),
                        quote.source,
                        updated_at,
                    ),
                )
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

        return QuoteSnapshot(
            ticker=ticker,
            asset_class=quote.asset_class,
            price=quote.price,
            change_24h_pct=quote.change_24h_pct,
            source=quote.source,
            updated_at=updated_at,
        )

    def get_quote(self, ticker: str) -> Optional[QuoteSnapshot]:
        """Fetch a single cached quote by ticker, or None if not cached."""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT ticker, asset_class, price, change_24h_pct, source, updated_at
                FROM quotes_cache
                WHERE ticker = ?
                """,
                (ticker.strip().upper(),),
            ).fetchone()
        if row is None:
            return None
        return QuoteSnapshot(
            ticker=row["ticker"],
            asset_class=AssetClass.from_str(row["asset_class"]),
            price=Decimal(row["price"]),
            change_24h_pct=Decimal(row["change_24h_pct"]),
            source=row["source"],
            updated_at=row["updated_at"],
        )

    def list_quotes(self) -> dict[str, QuoteSnapshot]:
        """Return all cached quotes keyed by uppercase ticker."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT ticker, asset_class, price, change_24h_pct, source, updated_at
                FROM quotes_cache
                ORDER BY ticker ASC
                """
            ).fetchall()
        result: dict[str, QuoteSnapshot] = {}
        for row in rows:
            q = QuoteSnapshot(
                ticker=row["ticker"],
                asset_class=AssetClass.from_str(row["asset_class"]),
                price=Decimal(row["price"]),
                change_24h_pct=Decimal(row["change_24h_pct"]),
                source=row["source"],
                updated_at=row["updated_at"],
            )
            result[q.ticker] = q
        return result

    # ------------------------------------------------------------------
    # Watchlist CRUD
    # ------------------------------------------------------------------
    def add_watchlist(self, ticker: str, asset_class: AssetClass) -> None:
        """Add or update a ticker in the local watchlist."""
        clean_ticker = ticker.strip().upper()
        if not clean_ticker:
            raise ValueError("Ticker cannot be empty.")
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                self._conn.execute(
                    """
                    INSERT INTO watchlist (ticker, asset_class, added_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(ticker) DO UPDATE SET
                        asset_class = excluded.asset_class
                    """,
                    (clean_ticker, asset_class.value, _utc_now_iso()),
                )
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    def remove_watchlist(self, ticker: str) -> bool:
        """Remove a ticker from the watchlist."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                cur = self._conn.execute(
                    "DELETE FROM watchlist WHERE ticker = ?", (ticker.strip().upper(),)
                )
                deleted = cur.rowcount > 0
                self._conn.execute("COMMIT;")
                return deleted
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    def list_watchlist(self) -> list[dict[str, str]]:
        """Return all watchlist entries sorted by ticker."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT ticker, asset_class, added_at FROM watchlist ORDER BY ticker ASC"
            ).fetchall()
        return [
            {
                "ticker": row["ticker"],
                "asset_class": row["asset_class"],
                "added_at": row["added_at"],
            }
            for row in rows
        ]

    # ------------------------------------------------------------------
    # Alert Rules CRUD
    # ------------------------------------------------------------------
    def create_alert_rule(self, rule: AlertRule) -> AlertRule:
        """Persist a new local alert rule."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO alert_rules (ticker, condition, threshold, enabled, note)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        rule.ticker.strip().upper(),
                        rule.condition.value,
                        str(rule.threshold),
                        1 if rule.enabled else 0,
                        rule.note,
                    ),
                )
                rule_id = int(cur.lastrowid)
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

        return AlertRule(
            rule_id=rule_id,
            ticker=rule.ticker,
            condition=rule.condition,
            threshold=rule.threshold,
            enabled=rule.enabled,
            note=rule.note,
        )

    def list_alert_rules(self) -> list[AlertRule]:
        """Return all alert rules ordered by rule_id."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT rule_id, ticker, condition, threshold, enabled, note
                FROM alert_rules
                ORDER BY rule_id ASC
                """
            ).fetchall()
        return [
            AlertRule(
                rule_id=int(row["rule_id"]),
                ticker=row["ticker"],
                condition=AlertCondition.from_str(row["condition"]),
                threshold=Decimal(row["threshold"]),
                enabled=bool(row["enabled"]),
                note=row["note"],
            )
            for row in rows
        ]

    def toggle_alert_rule(self, rule_id: int) -> Optional[bool]:
        """Flip an alert rule's enabled flag. Returns the new boolean state or None if missing."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                row = self._conn.execute(
                    "SELECT enabled FROM alert_rules WHERE rule_id = ?", (rule_id,)
                ).fetchone()
                if row is None:
                    self._conn.execute("ROLLBACK;")
                    return None
                new_val = 0 if int(row["enabled"]) else 1
                self._conn.execute(
                    "UPDATE alert_rules SET enabled = ? WHERE rule_id = ?",
                    (new_val, rule_id),
                )
                self._conn.execute("COMMIT;")
                return bool(new_val)
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    def delete_alert_rule(self, rule_id: int) -> bool:
        """Delete an alert rule by ID."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                cur = self._conn.execute(
                    "DELETE FROM alert_rules WHERE rule_id = ?", (rule_id,)
                )
                deleted = cur.rowcount > 0
                self._conn.execute("COMMIT;")
                return deleted
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    # ------------------------------------------------------------------
    # Settings & Housekeeping
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        """Retrieve an application setting value."""
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        return row["value"] if row is not None else default

    def set_setting(self, key: str, value: str) -> None:
        """Persist an application setting value."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                self._conn.execute(
                    """
                    INSERT INTO app_settings (key, value)
                    VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (key, value),
                )
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    def clear_all_data(self) -> None:
        """Atomically wipe transactions, quotes, watchlist, and alert rules (preserves settings)."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                self._conn.execute("DELETE FROM transactions;")
                self._conn.execute("DELETE FROM quotes_cache;")
                self._conn.execute("DELETE FROM watchlist;")
                self._conn.execute("DELETE FROM alert_rules;")
                self._conn.execute("COMMIT;")
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise

    def close(self) -> None:
        """Close the underlying SQLite connection cleanly."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None  # type: ignore[assignment]
