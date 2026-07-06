"""BaseAgentOrchestrator – abstract class for streaming orchestrators."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, Optional

from common.models import InteractionChunk, InteractionRequest

logger = logging.getLogger(__name__)


class BaseAgentOrchestrator(ABC):
    """Abstract base for agent orchestrators that support streaming output.

    Subclasses implement ``_process`` to produce streaming chunks.
    """

    def __init__(self, service_name: str) -> None:
        self.service_name = service_name
        logger.info("Orchestrator initialised: %s", service_name)

    @abstractmethod
    async def _process(
        self,
        request: InteractionRequest,
    ) -> AsyncIterator[InteractionChunk]:
        """Process an interaction request and yield streaming chunks.

        Must be implemented by concrete orchestrator subclasses.
        """
        ...  # pragma: no cover

    async def run(
        self,
        request: InteractionRequest,
    ) -> AsyncIterator[InteractionChunk]:
        """Public entry point – delegates to ``_process`` with lifecycle hooks."""
        logger.info(
            "Orchestrator run started",
            extra={
                "service": self.service_name,
                "correlation_id": request.metadata.correlation_id,
            },
        )
        async for chunk in self._process(request):
            yield chunk
