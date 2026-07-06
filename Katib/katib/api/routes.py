"""Katib REST/SSE routes."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from katib.app_state import NotesUnavailable, get_notes_deps
from katib.core.gemini_client import upload_and_transcribe_audio
from katib.pipeline import run_pipeline
from katib.utils.prompts import get_prompt

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["katib"])


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@router.get("/health")
async def health() -> dict:
    """Liveness probe."""
    return {"status": "healthy", "service": "katib"}


@router.get("/notes/health")
async def notes_health() -> JSONResponse:
    try:
        await get_notes_deps()
    except NotesUnavailable as exc:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "detail": str(exc)},
        )
    return JSONResponse(content={"status": "ready", "service": "katib-notes"})


# ---------------------------------------------------------------------------
# Core endpoints (placeholder)
# ---------------------------------------------------------------------------
@router.post("/analyse")
async def analyse(
    file: UploadFile = File(...)
):
    """Primary analysis endpoint. Accepts an audio file and streams the transcription."""
    # Fetch business logic prompt directly from the backend Katib system
    prompt = get_prompt("transcription_prompt")
    logger.info(f"Analyse request received. File: {file.filename}, Internal Prompt loaded.")

    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    # Save file temporarily so gemini client can read it
    temp_dir = tempfile.mkdtemp()
    file_path = os.path.join(temp_dir, file.filename)

    with open(file_path, "wb") as f:
        f.write(await file.read())

    async def event_generator():
        try:
            async for chunk in upload_and_transcribe_audio(file_path, prompt):
                # SSE separates messages by a blank line, so wrap each chunk as data.
                yield {"data": chunk}
        finally:
            # Clean up the temp file
            if os.path.exists(file_path):
                os.remove(file_path)
            if os.path.exists(temp_dir):
                os.rmdir(temp_dir)

    return EventSourceResponse(event_generator())


async def _save_upload(file: UploadFile) -> str:
    suffix = Path(file.filename or "").suffix
    if len(suffix) > 12 or not suffix.replace(".", "").isalnum():
        suffix = ""
    descriptor, path = tempfile.mkstemp(prefix="katib-notes-", suffix=suffix)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            while chunk := await file.read(1024 * 1024):
                await asyncio.to_thread(handle.write, chunk)
    except Exception:
        with suppress(FileNotFoundError):
            os.remove(path)
        raise
    finally:
        await file.close()
    return path


@router.post("/notes")
async def notes(request: Request, file: UploadFile = File(...)):
    """Generate transcript and anchored notes as a live SSE stream."""

    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    try:
        deps = await get_notes_deps()
    except NotesUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    file_path = await _save_upload(file)
    queue: asyncio.Queue[dict[str, Any] | object] = asyncio.Queue()
    sentinel = object()

    async def emit(kind: str, payload: str) -> None:
        field = "text" if kind == "status" else "markdown"
        await queue.put({"type": kind, field: payload})

    async def produce() -> None:
        try:
            document = await run_pipeline(file_path, deps=deps, emit=emit)
            await emit("notes", document.markdown)
        except Exception as exc:
            logger.exception("Notes pipeline failed")
            await queue.put({"type": "error", "message": str(exc)})
        finally:
            await queue.put(sentinel)

    producer = asyncio.create_task(produce())

    async def event_generator():
        try:
            while True:
                item = await queue.get()
                if item is sentinel:
                    break
                yield {"data": json.dumps(item, ensure_ascii=False)}
        finally:
            if not producer.done():
                producer.cancel()
            with suppress(asyncio.CancelledError):
                await producer
            with suppress(FileNotFoundError):
                os.remove(file_path)

    return EventSourceResponse(event_generator())


@router.post("/interact")
async def interact(request: Request) -> JSONResponse:
    """Conversational interaction endpoint."""
    await request.json()
    logger.info("Interact request received")
    # TODO: wire to KatibService
    return JSONResponse(content={"status": "received"})


@router.post("/feedback")
async def feedback(request: Request) -> JSONResponse:
    """Governance issue-report endpoint."""
    await request.json()
    logger.info("Feedback received")
    return JSONResponse(content={"status": "acknowledged"})
