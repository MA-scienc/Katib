"""Typed structures used while assembling lesson notes."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceSentence(BaseModel):
    id: int
    text: str
    start: int
    end: int


class Bullet(BaseModel):
    text: str
    children: list["Bullet"] = Field(default_factory=list)


class PhraseBlock(BaseModel):
    order: int
    kind: Literal["verse", "intro", "unanchored", "unverified"] = "verse"
    verse_key: str | None = None
    ayah_id: int | None = None
    surah_name: str | None = None
    quoted_fragment: str | None = None
    possible_verse_key: str | None = None
    transliteration: str | None = None
    arabic_text: str | None = None
    english_translation: str | None = None
    commentary_text: str = ""
    needs_review: bool = False
    review_note: str | None = None
    translit_heading: str | None = None
    arabic_slice: str | None = None
    arabic_is_full_verse: bool = False
    alignment_confidence: Literal["exact", "low"] | None = None
    translation: str | None = None
    bullets: list[Bullet] = Field(default_factory=list)
    ungrouped: list[Bullet] = Field(default_factory=list)


class VerseSection(BaseModel):
    ayah_id: int
    verse_key: str
    surah_name: str
    blocks: list[PhraseBlock] = Field(default_factory=list)
    juz: int | None = None
    needs_review: bool = False
    full_arabic_text: str | None = None
    arabic_fallback: bool = False


class GroupedNotes(BaseModel):
    sections: list[VerseSection] = Field(default_factory=list)
    intro_blocks: list[PhraseBlock] = Field(default_factory=list)
    loose_blocks: list[PhraseBlock] = Field(default_factory=list)
    context_ayahs: list[dict[str, Any]] = Field(default_factory=list)


class NotesDocument(BaseModel):
    markdown: str
    structured: dict[str, Any] = Field(default_factory=dict)


class EditorBulletPlan(BaseModel):
    id: int
    children: list[int] = Field(default_factory=list)


class EditorPlan(BaseModel):
    translation_id: int | None = None
    bullets: list[EditorBulletPlan] = Field(default_factory=list)
