"""Pure markdown assembly for formatted notes."""

from __future__ import annotations

from typing import Any

from katib.anchoring.models import AnchorResult
from katib.formatting.alignment import juz_for_verse
from katib.formatting.config import NotesConfig
from katib.formatting.models import Bullet, GroupedNotes, PhraseBlock


def _escape(value: str) -> str:
    escaped = value.replace("\\", "\\\\")
    for char in ("`", "*", "_", "[", "]", "<", ">", "#"):
        escaped = escaped.replace(char, f"\\{char}")
    return escaped


def _render_bullets(lines: list[str], bullets: list[Bullet], indent: int = 0) -> None:
    prefix = "  " * indent + "- "
    for bullet in bullets:
        lines.append(f"{prefix}{_escape(bullet.text)}")
        _render_bullets(lines, bullet.children, indent + 1)


def _render_commentary(lines: list[str], block: PhraseBlock) -> None:
    if block.translation:
        lines.extend(["", f"_{_escape(block.translation)}_"])
    if block.bullets:
        lines.append("")
        _render_bullets(lines, block.bullets)
    if block.ungrouped:
        lines.extend(["", "#### Mazeed"])
        _render_bullets(lines, block.ungrouped)
    if block.review_note:
        lines.extend(["", f"> ⚠️ {_escape(block.review_note)}"])


def _render_phrase(
    lines: list[str],
    block: PhraseBlock,
    fallback: bool,
    config: NotesConfig,
) -> None:
    heading = block.translit_heading or block.quoted_fragment or "Recited phrase"
    lines.extend(["", f"### {_escape(heading)}"])
    if not fallback and block.arabic_slice:
        lines.extend(["", f"> {block.arabic_slice}"])
    if config.show_english_reference and block.english_translation:
        lines.extend(
            ["", f"> English reference: {_escape(block.english_translation)}"]
        )
    _render_commentary(lines, block)


def _render_loose(lines: list[str], block: PhraseBlock) -> None:
    if block.kind == "intro":
        lines.extend(["", "## Muqaddama"])
        _render_commentary(lines, block)
        return
    quote = block.quoted_fragment or ""
    lines.extend(["", f"> {_escape(quote)}"])
    possible = block.verse_key or block.possible_verse_key
    suffix = f" Possibly {possible}, unverified." if possible else ""
    lines.append(f"> ⚠️ Unplaced quote.{suffix}")
    _render_commentary(lines, block)


def _title(grouped: GroupedNotes, result: AnchorResult) -> str:
    if not grouped.sections:
        return "# Lesson Notes"
    surah = grouped.sections[0].surah_name or (
        result.lesson_range.surah_name if result.lesson_range else ""
    )
    if result.lesson_range is not None:
        start = juz_for_verse(
            f"{result.lesson_range.surah_id}:{result.lesson_range.start_ayah}"
        )
        end = juz_for_verse(
            f"{result.lesson_range.surah_id}:{result.lesson_range.end_ayah}"
        )
    else:
        juz_values = [
            section.juz or juz_for_verse(section.verse_key)
            for section in grouped.sections
        ]
        start, end = min(juz_values), max(juz_values)
    juz = str(start) if start == end else f"{start}-{end}"
    return f"# Surah {surah} - Juz {juz}"


def to_markdown(
    grouped: GroupedNotes,
    raw_result: AnchorResult | dict[str, Any],
    config: NotesConfig,
) -> str:
    result = (
        raw_result
        if isinstance(raw_result, AnchorResult)
        else AnchorResult.model_validate(raw_result)
    )
    lines = [_title(grouped, result)]
    failed = result.anchor_confidence == "failed" or result.lesson_range is None
    if failed:
        lines.extend(
            ["", "> ⚠️ Verses could not be anchored - references omitted."]
        )
    elif result.anchor_confidence == "low" and config.low_confidence_banner:
        lines.extend(
            ["", "> ⚠️ Anchoring confidence LOW - verify verse references."]
        )

    for block in grouped.intro_blocks:
        _render_loose(lines, block)

    range_crosses_juz = (
        result.lesson_range is not None
        and juz_for_verse(
            f"{result.lesson_range.surah_id}:{result.lesson_range.start_ayah}"
        )
        != juz_for_verse(
            f"{result.lesson_range.surah_id}:{result.lesson_range.end_ayah}"
        )
    )
    for section in grouped.sections:
        badge = "  ⚠️ _Reference needs checking_" if section.needs_review else ""
        lines.extend(["", f"## Ayat {section.ayah_id}{badge}"])
        if range_crosses_juz and section.juz is not None:
            lines.extend(["", f"_Juz {section.juz}_"])
        if section.arabic_fallback and section.full_arabic_text:
            lines.extend(
                [
                    "",
                    f"> {section.full_arabic_text}",
                    "",
                    "_(poora verse - reference)_",
                ]
            )
        for block in section.blocks:
            _render_phrase(lines, block, section.arabic_fallback, config)

    for block in sorted(grouped.loose_blocks, key=lambda item: item.order):
        _render_loose(lines, block)

    if grouped.context_ayahs and not failed:
        lines.extend(["", "### Is range mein jo aayaat recite nahi hueen"])
        for context in grouped.context_ayahs:
            lines.extend(
                [
                    "",
                    f"**{_escape(str(context.get('verse_key', '')))} - context only**",
                ]
            )
            if context.get("arabic_text"):
                lines.append(f"> {context['arabic_text']}")
            if context.get("transliteration"):
                lines.append(_escape(str(context["transliteration"])))

    if result.review_notes:
        lines.extend(["", "### Review notes"])
        for note in result.review_notes:
            lines.append(f"- {_escape(note)}")

    if len(lines) == 1 and not result.segments:
        lines.extend(["", "_No transcript content was available._"])
    return "\n".join(lines).rstrip() + "\n"
