from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

import katib.api.routes as routes_module
import katib.app_state as app_state
import katib.pipeline.orchestrator as orchestrator
from katib.anchoring import AnchorConfig, Span
from katib.app_state import NotesDeps, NotesUnavailable
from katib.formatting import NotesConfig, NotesDocument


def fake_deps() -> NotesDeps:
    return NotesDeps(
        qdrant=object(),
        sparse=object(),
        dense=None,
        surah_lengths={2: 286},
        gemini=object(),
        anchor_config=AnchorConfig(sparse_accept=1.0, sparse_margin=0.1),
        notes_config=NotesConfig(),
    )


def test_notes_gate_requires_calibration_without_local_override(monkeypatch) -> None:
    monkeypatch.setattr(app_state.settings, "notes_enabled", True)
    monkeypatch.setattr(app_state.settings, "notes_allow_uncalibrated", False)

    with pytest.raises(NotesUnavailable, match="sparse anchoring thresholds"):
        app_state._validate_gate(AnchorConfig())


def test_notes_gate_allows_local_uncalibrated_mode(monkeypatch) -> None:
    monkeypatch.setattr(app_state.settings, "notes_enabled", True)
    monkeypatch.setattr(app_state.settings, "notes_allow_uncalibrated", True)
    monkeypatch.setattr(app_state.settings, "qdrant_endpoint_url", "https://qdrant.test")

    app_state._validate_gate(AnchorConfig())


def test_collection_schema_requires_integer_window_filter_indexes(
    monkeypatch,
) -> None:
    monkeypatch.setattr(app_state.settings, "qdrant_collection", "quran_hybrid")
    missing = SimpleNamespace(payload_schema={})

    with pytest.raises(NotesUnavailable, match="surah_id, ayah_id"):
        app_state._validate_collection_schema(missing)

    ready = SimpleNamespace(
        payload_schema={
            "surah_id": SimpleNamespace(data_type=SimpleNamespace(value="integer")),
            "ayah_id": SimpleNamespace(data_type=SimpleNamespace(value="integer")),
        }
    )
    app_state._validate_collection_schema(ready)


async def test_pipeline_emits_transcript_before_formatting(monkeypatch) -> None:
    events: list[tuple[str, str]] = []
    order: list[str] = []

    async def fake_transcribe(*_: object, **__: object) -> list[Span]:
        order.append("transcribe")
        return [
            Span(type="ayah_quote", text="wala takoonoo"),
            Span(type="commentary", text="teacher explanation"),
        ]

    def fake_anchor(*_: object, **__: object) -> dict:
        order.append("anchor")
        return {
            "lesson_range": None,
            "anchor_confidence": "failed",
            "segments": [],
            "context_ayahs": [],
            "review_notes": [],
        }

    async def fake_format(*_: object, **__: object) -> NotesDocument:
        order.append("format")
        return NotesDocument(markdown="# Notes")

    async def emit(kind: str, payload: str) -> None:
        events.append((kind, payload))

    monkeypatch.setattr(orchestrator, "transcribe_to_spans", fake_transcribe)
    monkeypatch.setattr(orchestrator, "anchor_lesson", fake_anchor)
    monkeypatch.setattr(orchestrator, "format_notes", fake_format)

    result = await orchestrator.run_pipeline("audio.mp3", deps=fake_deps(), emit=emit)
    assert result.markdown == "# Notes"
    assert order == ["transcribe", "anchor", "format"]
    kinds = [kind for kind, _ in events]
    assert kinds.index("transcript") < kinds.index("status", 1)
    assert "notes" not in kinds


def build_test_app() -> FastAPI:
    app = FastAPI()
    app.include_router(routes_module.router)
    return app


async def test_notes_route_returns_503_before_stream(monkeypatch) -> None:
    async def unavailable():
        raise NotesUnavailable("thresholds are not calibrated")

    monkeypatch.setattr(routes_module, "get_notes_deps", unavailable)
    transport = httpx.ASGITransport(app=build_test_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/notes",
            files={"file": ("lesson.mp3", b"audio", "audio/mpeg")},
        )
    assert response.status_code == 503
    assert "not calibrated" in response.json()["detail"]


async def test_notes_route_streams_wire_events_in_order(monkeypatch) -> None:
    async def get_deps():
        return fake_deps()

    async def fake_pipeline(path: str, *, deps: NotesDeps, emit) -> NotesDocument:
        assert Path(path).exists()
        assert deps is not None
        await emit("status", "Transcribing")
        await emit("transcript", "# Transcript")
        return NotesDocument(markdown="# Notes")

    monkeypatch.setattr(routes_module, "get_notes_deps", get_deps)
    monkeypatch.setattr(routes_module, "run_pipeline", fake_pipeline)
    transport = httpx.ASGITransport(app=build_test_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/notes",
            files={"file": ("lesson.mp3", b"audio", "audio/mpeg")},
        )
    assert response.status_code == 200
    frames = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert [frame["type"] for frame in frames] == [
        "status",
        "transcript",
        "notes",
    ]
    assert frames[-1]["markdown"] == "# Notes"


async def test_event_generator_cancels_pipeline_and_cleans_temp_file(
    monkeypatch,
) -> None:
    started = asyncio.Event()
    cancelled = asyncio.Event()
    captured_path: Path | None = None

    async def get_deps():
        return fake_deps()

    async def hanging_pipeline(path: str, *, deps: NotesDeps, emit) -> NotesDocument:
        nonlocal captured_path
        captured_path = Path(path)
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    monkeypatch.setattr(routes_module, "get_notes_deps", get_deps)
    monkeypatch.setattr(routes_module, "run_pipeline", hanging_pipeline)
    upload = SimpleNamespace(
        filename="lesson.mp3",
        read=None,
    )
    chunks = iter([b"audio", b""])

    async def read(_: int) -> bytes:
        return next(chunks)

    async def close() -> None:
        return None

    upload.read = read
    upload.close = close
    response = await routes_module.notes(SimpleNamespace(), upload)
    iterator = response.body_iterator
    read_task = asyncio.create_task(anext(iterator))
    await started.wait()
    read_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await read_task
    await asyncio.wait_for(cancelled.wait(), timeout=1)
    assert captured_path is not None
    assert not captured_path.exists()
