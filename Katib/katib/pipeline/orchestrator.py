"""End-to-end transcription, anchoring, and formatting pipeline."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from functools import partial

from katib.anchoring import Span, anchor_lesson
from katib.app_state import NotesDeps
from katib.config import settings
from katib.core.gemini_client import transcribe_to_spans
from katib.formatting import NotesDocument, format_notes
from katib.utils.prompts import get_prompt

Emit = Callable[[str, str], Awaitable[None]]


def reconstruct_transcript(spans: list[Span]) -> str:
    lines = ["# Transcript"]
    for span in spans:
        if span.type == "ayah_quote":
            lines.extend(["", f"> **Recited:** {span.text}"])
        else:
            lines.extend(["", span.text])
    return "\n".join(lines).rstrip() + "\n"


async def run_pipeline(
    audio_path: str,
    *,
    deps: NotesDeps,
    emit: Emit,
) -> NotesDocument:
    anchor_mode = "hybrid" if deps.anchor_config.use_dense_fallback else "sparse"
    calibrated = (
        deps.anchor_config.hybrid_thresholds_calibrated
        if deps.anchor_config.use_dense_fallback
        else deps.anchor_config.sparse_thresholds_calibrated
    )
    if settings.notes_allow_uncalibrated and not calibrated:
        await emit(
            "status",
            f"Development mode: {anchor_mode} thresholds are uncalibrated; "
            "uncertain references will remain flagged.",
        )
    await emit("status", "Transcribing audio into phrase-level spans...")
    spans = await transcribe_to_spans(
        audio_path,
        deps.gemini,
        get_prompt("transcription_spans_prompt"),
        model=deps.notes_config.editor_model,
    )
    await emit("transcript", reconstruct_transcript(spans))

    await emit("status", "Anchoring recited phrases to Quran verses...")
    anchor_call = partial(
        anchor_lesson,
        spans,
        deps.qdrant,
        deps.dense,
        deps.sparse,
        deps.surah_lengths,
        deps.anchor_config,
    )
    result = await asyncio.to_thread(anchor_call)

    await emit("status", "Organizing the lesson notes...")
    notes = await format_notes(result, deps.gemini, deps.notes_config)
    await emit("status", "Notes are ready.")
    return notes
