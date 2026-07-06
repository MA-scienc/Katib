"""HTTP client tooling built on httpx with resilience helpers."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import httpx

logger = logging.getLogger(__name__)

# Default timeout for HTTP requests (seconds).
DEFAULT_TIMEOUT = 30.0


async def make_request(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    json: Optional[Dict[str, Any]] = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> httpx.Response:
    """Make an async HTTP request with structured logging.

    Parameters
    ----------
    method:
        HTTP method (GET, POST, etc.).
    url:
        Target URL.
    headers:
        Optional request headers.
    json:
        Optional JSON body.
    timeout:
        Request timeout in seconds.

    Returns
    -------
    httpx.Response
    """
    async with httpx.AsyncClient(timeout=timeout) as client:
        logger.debug("HTTP %s %s", method, url)
        response = await client.request(
            method, url, headers=headers, json=json
        )
        logger.debug(
            "HTTP %s %s -> %d",
            method,
            url,
            response.status_code,
        )
        return response


async def get(url: str, **kwargs: Any) -> httpx.Response:
    """Convenience async GET."""
    return await make_request("GET", url, **kwargs)


async def post(url: str, **kwargs: Any) -> httpx.Response:
    """Convenience async POST."""
    return await make_request("POST", url, **kwargs)
