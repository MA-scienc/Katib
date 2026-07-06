"""Convert an AnchorResult into deterministic note sections."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from katib.anchoring.models import AnchorResult, Segment
from katib.formatting.models import GroupedNotes, PhraseBlock, VerseSection


def _append_commentary(block: PhraseBlock, text: str) -> None:
    block.commentary_text = f"{block.commentary_text}\n{text}".strip()


def _verse_block(segment: Segment, *, kind: str = "verse") -> PhraseBlock:
    ayah_id = (
        int(segment.verse_key.split(":", maxsplit=1)[1])
        if segment.verse_key
        else None
    )
    return PhraseBlock(
        order=segment.order,
        kind=kind,
        verse_key=segment.verse_key,
        ayah_id=ayah_id,
        surah_name=segment.surah_name,
        quoted_fragment=segment.quoted_fragment,
        possible_verse_key=segment.possible_verse_key,
        transliteration=segment.transliteration,
        arabic_text=segment.arabic_text,
        english_translation=segment.english_translation,
        needs_review=segment.needs_review or kind != "verse",
        review_note=segment.review_note,
        translit_heading=segment.quoted_fragment,
    )


def build_sections(raw_result: AnchorResult | dict[str, Any]) -> GroupedNotes:
    result = (
        raw_result
        if isinstance(raw_result, AnchorResult)
        else AnchorResult.model_validate(raw_result)
    )
    grouped = GroupedNotes(
        context_ayahs=[item.model_dump() for item in result.context_ayahs]
    )
    failed = result.anchor_confidence == "failed" or result.lesson_range is None
    sections: OrderedDict[str, VerseSection] = OrderedDict()
    current: PhraseBlock | None = None

    for segment in sorted(result.segments, key=lambda item: item.order):
        if segment.type == "commentary":
            text = segment.text or ""
            if current is None:
                current = PhraseBlock(order=segment.order, kind="intro")
                grouped.intro_blocks.append(current)
            _append_commentary(current, text)
            continue

        if segment.type == "verse":
            if failed:
                current = _verse_block(segment, kind="unverified")
                grouped.loose_blocks.append(current)
                continue
            current = _verse_block(segment)
            assert current.verse_key is not None
            assert current.ayah_id is not None
            section = sections.setdefault(
                current.verse_key,
                VerseSection(
                    ayah_id=current.ayah_id,
                    verse_key=current.verse_key,
                    surah_name=current.surah_name or "",
                ),
            )
            section.blocks.append(current)
            section.needs_review = section.needs_review or current.needs_review
            continue

        current = PhraseBlock(
            order=segment.order,
            kind="unanchored",
            quoted_fragment=segment.quoted_fragment,
            possible_verse_key=segment.possible_verse_key,
            needs_review=True,
            review_note=segment.review_note,
            translit_heading=segment.quoted_fragment,
        )
        grouped.loose_blocks.append(current)

    grouped.sections = sorted(sections.values(), key=lambda section: section.ayah_id)
    return grouped
