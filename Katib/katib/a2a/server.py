"""A2A protocol server – endpoint handlers for Katib."""

from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from katib.a2a.agent_card import build_agent_card
from katib.a2a.storage import TaskStore

logger = logging.getLogger(__name__)

router = APIRouter(tags=["a2a"])

_task_store = TaskStore()


# ---------------------------------------------------------------------------
# Well-known agent card
# ---------------------------------------------------------------------------
@router.get("/.well-known/agent.json")
async def agent_card() -> Dict[str, Any]:
    """Serve the A2A agent card."""
    return build_agent_card()


# ---------------------------------------------------------------------------
# A2A message endpoints
# ---------------------------------------------------------------------------
@router.post("/v1/message:send")
async def message_send(request: Request) -> JSONResponse:
    """Handle a synchronous A2A message send."""
    body = await request.json()
    logger.info("A2A message:send received")
    # TODO: dispatch through KatibService
    task = _task_store.create_task()
    return JSONResponse(content=task.model_dump(mode="json"))


@router.post("/v1/message:stream")
async def message_stream(request: Request) -> JSONResponse:
    """Handle a streaming A2A message send."""
    body = await request.json()
    logger.info("A2A message:stream received")
    # TODO: implement SSE streaming response
    task = _task_store.create_task()
    return JSONResponse(content=task.model_dump(mode="json"))


# ---------------------------------------------------------------------------
# Task retrieval
# ---------------------------------------------------------------------------
@router.get("/v1/tasks/{task_id}")
async def get_task(task_id: str) -> JSONResponse:
    """Retrieve an A2A task by ID."""
    task = _task_store.get_task(task_id)
    if task is None:
        return JSONResponse(status_code=404, content={"error": "Task not found"})
    return JSONResponse(content=task.model_dump(mode="json"))
