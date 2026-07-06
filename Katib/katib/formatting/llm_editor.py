"""Constrained Gemini editor that returns sentence IDs only."""

from __future__ import annotations

import json
from typing import Any

from google.genai import types

from katib.formatting.config import NotesConfig
from katib.formatting.models import EditorBulletPlan, EditorPlan, SourceSentence


class NotesEditorError(RuntimeError):
    pass


def _parse_plan(response: Any) -> EditorPlan:
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, EditorPlan):
        return parsed
    if parsed is not None:
        return EditorPlan.model_validate(parsed)
    text = getattr(response, "text", None)
    if not text:
        raise NotesEditorError("notes editor returned an empty response")
    return EditorPlan.model_validate_json(text)


async def organize(
    llm: Any,
    sentences: list[SourceSentence],
    prompt: str,
    config: NotesConfig,
) -> EditorPlan:
    """Ask Gemini only for an ID-based organization plan."""

    if not sentences:
        return EditorPlan()
    payload = {
        "sentences": [
            {"id": sentence.id, "text": sentence.text} for sentence in sentences
        ]
    }
    response = await llm.aio.models.generate_content(
        model=config.editor_model,
        contents=json.dumps(payload, ensure_ascii=False),
        config=types.GenerateContentConfig(
            system_instruction=prompt,
            temperature=config.editor_temperature,
            response_mime_type="application/json",
            response_schema=EditorPlan,
        ),
    )
    return _parse_plan(response)


def merge_plans(plans: list[EditorPlan]) -> EditorPlan:
    translations = [
        plan.translation_id
        for plan in plans
        if plan.translation_id is not None
    ]
    translation_id = min(translations) if translations else None
    bullets: list[EditorBulletPlan] = []
    for plan in plans:
        if plan.translation_id is not None and plan.translation_id != translation_id:
            bullets.append(EditorBulletPlan(id=plan.translation_id))
        bullets.extend(plan.bullets)
    return EditorPlan(translation_id=translation_id, bullets=bullets)
