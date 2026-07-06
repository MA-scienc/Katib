"""Sentence provenance and deterministic reconstruction helpers."""

from __future__ import annotations

import re

from katib.anchoring.normalize import normalize
from katib.formatting.models import (
    Bullet,
    EditorPlan,
    SourceSentence,
)

_BOUNDARY = re.compile(r"(?:[.!?]+(?=\s|$)|\r?\n+|$)")


def split_sentences(text: str) -> list[SourceSentence]:
    """Split text while retaining exact source offsets."""

    records: list[SourceSentence] = []
    cursor = 0
    for boundary in _BOUNDARY.finditer(text):
        raw_start = cursor
        raw_end = boundary.end()
        cursor = raw_end
        while raw_start < raw_end and text[raw_start].isspace():
            raw_start += 1
        while raw_end > raw_start and text[raw_end - 1].isspace():
            raw_end -= 1
        if raw_start < raw_end:
            records.append(
                SourceSentence(
                    id=len(records),
                    text=text[raw_start:raw_end],
                    start=raw_start,
                    end=raw_end,
                )
            )
    return records


def canonicalize_sentences(
    sentences: list[SourceSentence],
) -> tuple[list[SourceSentence], dict[int, int]]:
    """Collapse only deterministic normalized duplicates."""

    canonical: list[SourceSentence] = []
    mapping: dict[int, int] = {}
    seen: dict[str, int] = {}
    for sentence in sentences:
        key = normalize(sentence.text)
        if key in seen:
            mapping[sentence.id] = seen[key]
            continue
        seen[key] = sentence.id
        mapping[sentence.id] = sentence.id
        canonical.append(sentence)
    return canonical, mapping


def chunk_sentences(
    sentences: list[SourceSentence],
    max_chars: int,
) -> list[list[SourceSentence]]:
    chunks: list[list[SourceSentence]] = []
    current: list[SourceSentence] = []
    current_chars = 0
    for sentence in sentences:
        added = len(sentence.text) + (1 if current else 0)
        if current and current_chars + added > max_chars:
            chunks.append(current)
            current = []
            current_chars = 0
        current.append(sentence)
        current_chars += len(sentence.text) + (1 if current_chars else 0)
    if current:
        chunks.append(current)
    return chunks


def reconstruct_plan(
    sentences: list[SourceSentence],
    plan: EditorPlan,
) -> tuple[str | None, list[Bullet], list[Bullet]]:
    """Validate an ID plan and reconstruct exact source text."""

    by_id = {sentence.id: sentence for sentence in sentences}
    used: set[int] = set()
    translation: str | None = None
    if plan.translation_id in by_id:
        translation = by_id[plan.translation_id].text
        used.add(plan.translation_id)

    bullets: list[Bullet] = []
    for planned in plan.bullets:
        if planned.id not in by_id or planned.id in used:
            continue
        used.add(planned.id)
        children: list[Bullet] = []
        for child_id in planned.children:
            if child_id not in by_id or child_id in used:
                continue
            used.add(child_id)
            children.append(Bullet(text=by_id[child_id].text))
        bullets.append(Bullet(text=by_id[planned.id].text, children=children))

    ungrouped = [
        Bullet(text=sentence.text) for sentence in sentences if sentence.id not in used
    ]
    return translation, bullets, ungrouped
