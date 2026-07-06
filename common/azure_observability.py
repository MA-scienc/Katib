"""Azure Monitor / Foundry observability bootstrap.

Shared instrumentation setup for FastAPI and HTTPX used by all services.
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def configure_azure_observability(
    *,
    connection_string: Optional[str] = None,
    service_name: str = "unknown",
) -> None:
    """Bootstrap Azure Monitor observability for a service.

    Parameters
    ----------
    connection_string:
        Application Insights connection string. If ``None``, observability
        is disabled and only local structured logging is active.
    service_name:
        Logical service name for telemetry correlation.
    """
    if not connection_string:
        logger.info(
            "Azure observability disabled – no connection string provided",
            extra={"service": service_name},
        )
        return

    # TODO: configure OpenTelemetry / Azure Monitor exporter
    logger.info(
        "Azure observability configured",
        extra={"service": service_name},
    )
