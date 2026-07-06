"""Structured JSON logging with configurable levels."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # Merge extra fields attached via ``extra={}``
        for key in ("correlation_id", "service", "conversation_id"):
            value = getattr(record, key, None)
            if value is not None:
                log_entry[key] = value
        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry, default=str)


def configure_logging(
    *,
    level: str = "INFO",
    service_name: Optional[str] = None,
) -> None:
    """Bootstrap structured JSON logging for a service.

    Parameters
    ----------
    level:
        Root log level (e.g. ``"DEBUG"``, ``"INFO"``).
    service_name:
        Optional service name injected into every log record.
    """
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJsonFormatter())
    root.handlers = [handler]

    if service_name:
        old_factory = logging.getLogRecordFactory()

        def _factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
            record = old_factory(*args, **kwargs)
            record.service = service_name  # type: ignore[attr-defined]
            return record

        logging.setLogRecordFactory(_factory)
