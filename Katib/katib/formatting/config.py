"""Configuration for the notes formatter."""

from __future__ import annotations

from pydantic import BaseModel, Field


class NotesConfig(BaseModel):
    editor_model: str = "gemini-3.5-flash"
    editor_temperature: float = 0.0
    align_accept: float = Field(0.6, ge=0.0, le=1.0)
    align_margin: float = Field(0.15, ge=0.0, le=1.0)
    align_min_tokens: int = Field(2, ge=1)
    preserve_on_llm_error: bool = True
    show_english_reference: bool = False
    low_confidence_banner: bool = True
    max_commentary_chars_per_call: int = Field(6000, ge=256)
