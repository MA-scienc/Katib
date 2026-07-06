"""Tenacity-based retry policies for client and query calls."""

from __future__ import annotations

import logging
from typing import Any

from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)


def _log_retry(retry_state: RetryCallState) -> None:
    """Log each retry attempt."""
    logger.warning(
        "Retrying %s (attempt %d)",
        retry_state.fn.__name__ if retry_state.fn else "unknown",
        retry_state.attempt_number,
    )


def create_client_retry_policy(
    *,
    max_attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 10.0,
) -> Any:
    """Create a Tenacity retry decorator for HTTP client calls.

    Parameters
    ----------
    max_attempts:
        Maximum number of attempts before giving up.
    min_wait:
        Minimum exponential backoff wait (seconds).
    max_wait:
        Maximum exponential backoff wait (seconds).
    """
    return retry(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(min=min_wait, max=max_wait),
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
        before_sleep=_log_retry,
        reraise=True,
    )


def create_sql_query_retry_policy(
    *,
    max_attempts: int = 3,
    min_wait: float = 0.5,
    max_wait: float = 5.0,
) -> Any:
    """Create a Tenacity retry decorator for SQL query calls."""
    return retry(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(min=min_wait, max=max_wait),
        retry=retry_if_exception_type(Exception),
        before_sleep=_log_retry,
        reraise=True,
    )
