"""Typed input and output contracts for verse anchoring."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from katib.anchoring.config import MAX_AYAH_GLOBAL

SpanType = Literal["ayah_quote", "commentary"]
SegmentType = Literal["verse", "commentary", "unanchored_quote"]


class Span(BaseModel):
    """One tagged transcription span."""

    model_config = ConfigDict(extra="forbid")

    type: SpanType
    text: str
    spoken_ayah_number: int | None = Field(default=None, ge=1, le=MAX_AYAH_GLOBAL)

    @field_validator("text")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("span text must not be blank")
        return value


class LessonRange(BaseModel):
    surah_id: int
    surah_name: str
    start_ayah: int
    end_ayah: int


class Segment(BaseModel):
    """A spoken output segment.

    Fields that apply only to one segment type remain optional so the serialized
    contract is easy for the later Formatter stage to consume.
    """

    order: int
    type: SegmentType
    text: str | None = None
    verse_key: str | None = None
    possible_verse_key: str | None = None
    surah_name: str | None = None
    arabic_text: str | None = None
    transliteration: str | None = None
    english_translation: str | None = None
    roman_urdu: str | None = None
    quoted_fragment: str | None = None
    match_method: str | None = None
    match_score: float | None = None
    needs_review: bool
    review_note: str | None = None


class ContextAyah(BaseModel):
    type: Literal["context_verse"] = "context_verse"
    verse_key: str
    surah_name: str
    arabic_text: str | None = None
    transliteration: str | None = None
    english_translation: str | None = None
    roman_urdu: str | None = None
    quoted_fragment: None = None


class AnchorResult(BaseModel):
    lesson_range: LessonRange | None
    anchor_confidence: Literal["high", "low", "failed"]
    segments: list[Segment]
    context_ayahs: list[ContextAyah]
    review_notes: list[str]


def parse_spans(raw: Any) -> list[Span]:
    """Validate a raw Gemini spans payload."""

    if not isinstance(raw, list):
        raise ValueError("spans payload must be a list")
    return [Span.model_validate(item) for item in raw]
