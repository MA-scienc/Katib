from __future__ import annotations

import json
from pathlib import Path

from katib.anchoring.models import parse_spans
from katib.formatting.grouping import build_sections
from katib.utils.prompts import get_prompt


def test_phrase_level_prompt_is_registered_and_explicit() -> None:
    prompts_dir = Path(__file__).parents[1] / "katib" / "prompts"
    manifest = json.loads((prompts_dir / "manifest.json").read_text(encoding="utf-8"))
    assert "transcription_spans_prompt" in manifest["prompts"]
    prompt = get_prompt("transcription_spans_prompt")
    assert "one separate `ayah_quote` span per recited phrase" in prompt
    assert "consecutive with no" in prompt


def test_consecutive_quote_spans_can_form_distinct_phrase_blocks() -> None:
    spans = parse_spans(
        [
            {"type": "ayah_quote", "text": "wala takoonoo"},
            {"type": "ayah_quote", "text": "wala tashtaroo"},
        ]
    )
    result = {
        "lesson_range": {
            "surah_id": 2,
            "surah_name": "Al-Baqarah",
            "start_ayah": 41,
            "end_ayah": 41,
        },
        "anchor_confidence": "high",
        "segments": [
            {
                "order": index,
                "type": "verse",
                "verse_key": "2:41",
                "surah_name": "Al-Baqarah",
                "quoted_fragment": span.text,
                "needs_review": False,
            }
            for index, span in enumerate(spans)
        ],
        "context_ayahs": [],
        "review_notes": [],
    }
    grouped = build_sections(result)
    assert len(grouped.sections) == 1
    assert [block.quoted_fragment for block in grouped.sections[0].blocks] == [
        "wala takoonoo",
        "wala tashtaroo",
    ]
