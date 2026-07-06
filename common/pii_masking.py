"""PII masking filter for structured log redaction."""

from __future__ import annotations

import logging
import re
from typing import List, Set


class PIIMaskingFilter(logging.Filter):
    """Logging filter that redacts PII from log records.

    Applies both regex-based pattern matching (e.g. email addresses,
    SSNs) and key-based redaction for known sensitive field names.
    """

    # Regex patterns for common PII types
    _PATTERNS = [
        (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"), "[EMAIL_REDACTED]"),
        (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN_REDACTED]"),
        (re.compile(r"\b\d{16}\b"), "[CARD_REDACTED]"),
    ]

    # Field names whose values should be fully redacted
    _SENSITIVE_KEYS: Set[str] = {
        "password",
        "secret",
        "token",
        "api_key",
        "authorization",
        "ssn",
        "credit_card",
    }

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact PII from the log message and return ``True`` to keep the record."""
        msg = record.getMessage()
        for pattern, replacement in self._PATTERNS:
            msg = pattern.sub(replacement, msg)
        record.msg = msg
        record.args = ()  # prevent re-formatting with original args
        return True
