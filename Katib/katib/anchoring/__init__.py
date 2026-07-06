"""Public surface for Katib's deterministic verse-anchoring stage."""

from __future__ import annotations

from katib.anchoring.anchor import anchor_lesson
from katib.anchoring.config import AnchorConfig
from katib.anchoring.models import AnchorResult, Span, parse_spans
from katib.anchoring.normalize import normalize
from katib.anchoring.surah_lengths import get_surah_lengths, surah_length

__all__ = [
    "AnchorConfig",
    "AnchorResult",
    "Span",
    "anchor_lesson",
    "get_surah_lengths",
    "normalize",
    "parse_spans",
    "surah_length",
]
