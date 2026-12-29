"""Rotating file logger and thread-safe GUI status queue handler."""

from __future__ import annotations

import logging
import queue
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from src.utils.config import get_studio_dir

LOGGER_NAME = "crypto_stock_portfolio_tracker"
_MAX_LOG_BYTES = 2 * 1024 * 1024  # 2 MB
_BACKUP_COUNT = 3


class QueueLogHandler(logging.Handler):
    """Thread-safe logging handler that pushes short log messages into a queue for the GUI."""

    def __init__(self, target_queue: "queue.Queue[str]", max_items: int = 200) -> None:
        super().__init__()
        self.target_queue = target_queue
        self.max_items = max_items

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            if self.target_queue.qsize() >= self.max_items:
                try:
                    self.target_queue.get_nowait()
                except queue.Empty:
                    pass
            self.target_queue.put_nowait(msg)
        except Exception:
            self.handleError(record)


def setup_logger(
    log_path: Optional[Path] = None,
    level: str = "INFO",
    status_queue: Optional["queue.Queue[str]"] = None,
) -> logging.Logger:
    """Configure and return the application rotating logger."""
    logger = logging.getLogger(LOGGER_NAME)
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False

    resolved_path = log_path if log_path is not None else (get_studio_dir() / "app.log")
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    # Avoid duplicating handlers if called multiple times
    has_file_handler = any(
        isinstance(h, RotatingFileHandler) and Path(h.baseFilename) == resolved_path.resolve()
        for h in logger.handlers
    )
    if not has_file_handler:
        file_handler = RotatingFileHandler(
            resolved_path,
            maxBytes=_MAX_LOG_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        )
        logger.addHandler(file_handler)

    if status_queue is not None:
        has_queue_handler = any(
            isinstance(h, QueueLogHandler) and h.target_queue is status_queue
            for h in logger.handlers
        )
        if not has_queue_handler:
            q_handler = QueueLogHandler(status_queue)
            q_handler.setLevel(logging.INFO)
            q_handler.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(q_handler)

    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """Return the root application logger or a named child logger."""
    if not name:
        return logging.getLogger(LOGGER_NAME)
    return logging.getLogger(f"{LOGGER_NAME}.{name}")
