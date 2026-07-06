"""Google Agent Development Kit (ADK) integration."""

from __future__ import annotations

import logging
from typing import Any, Optional, Protocol

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tool protocol
# ---------------------------------------------------------------------------
class AgentTool(Protocol):
    """Protocol for tools that can be registered with the ADK runtime."""

    @property
    def name(self) -> str: ...

    @property
    def description(self) -> str: ...

    async def execute(self, **kwargs: Any) -> Any: ...


# ---------------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------------
class ADKRuntime:
    """Integration wrapper for Google Agent Development Kit.

    Manages credential lifecycle, tool registration, and runtime
    interactions with the Google ADK agent runtime.
    """

    def __init__(
        self,
        *,
        project_id: Optional[str] = None,
    ) -> None:
        self._project_id = project_id
        self._tools: dict[str, AgentTool] = {}
        logger.info("ADKRuntime initialised")

    def register_tool(self, tool: AgentTool) -> None:
        """Register a tool with the ADK runtime."""
        self._tools[tool.name] = tool
        logger.info("Tool registered: %s", tool.name)

    async def invoke(self, tool_name: str, **kwargs: Any) -> Any:
        """Invoke a registered tool by name."""
        tool = self._tools.get(tool_name)
        if tool is None:
            raise ValueError(f"Tool not registered: {tool_name}")
        return await tool.execute(**kwargs)
