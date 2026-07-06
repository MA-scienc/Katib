"""Top-level notes formatting orchestration."""

from __future__ import annotations

from typing import Any

from katib.anchoring.models import AnchorResult
from katib.formatting.alignment import align_fragment_to_arabic, juz_for_verse
from katib.formatting.assembler import to_markdown
from katib.formatting.config import NotesConfig
from katib.formatting.grouping import build_sections
from katib.formatting.llm_editor import merge_plans, organize
from katib.formatting.models import (
    EditorBulletPlan,
    EditorPlan,
    NotesDocument,
    PhraseBlock,
)
from katib.formatting.sentences import (
    canonicalize_sentences,
    chunk_sentences,
    reconstruct_plan,
    split_sentences,
)
from katib.utils.prompts import get_prompt


async def _edit_block(block: PhraseBlock, llm: Any, config: NotesConfig, prompt: str) -> None:
    sentences = split_sentences(block.commentary_text)
    canonical, _ = canonicalize_sentences(sentences)
    if not canonical:
        return
    try:
        if llm is None:
            raise RuntimeError("notes editor is unavailable")
        plans = [
            await organize(llm, chunk, prompt, config)
            for chunk in chunk_sentences(canonical, config.max_commentary_chars_per_call)
        ]
        plan = merge_plans(plans)
    except Exception:
        if not config.preserve_on_llm_error:
            raise
        plan = EditorPlan(
            bullets=[EditorBulletPlan(id=sentence.id) for sentence in canonical]
        )
    block.translation, block.bullets, block.ungrouped = reconstruct_plan(canonical, plan)


async def format_notes(
    raw_result: AnchorResult | dict[str, Any],
    llm: Any,
    config: NotesConfig | None = None,
) -> NotesDocument:
    settings = config or NotesConfig()
    result = (
        raw_result
        if isinstance(raw_result, AnchorResult)
        else AnchorResult.model_validate(raw_result)
    )
    grouped = build_sections(result)
    prompt = get_prompt("notes_editor_prompt")

    all_blocks = [
        *grouped.intro_blocks,
        *grouped.loose_blocks,
        *(block for section in grouped.sections for block in section.blocks),
    ]
    for block in all_blocks:
        await _edit_block(block, llm, settings, prompt)

    for section in grouped.sections:
        section.juz = juz_for_verse(section.verse_key)
        alignments = []
        for block in section.blocks:
            alignment = align_fragment_to_arabic(
                block.quoted_fragment or "",
                block.transliteration or "",
                block.arabic_text or "",
                settings,
            )
            block.alignment_confidence = alignment.confidence
            block.arabic_slice = alignment.arabic_slice
            alignments.append(alignment)
        section.arabic_fallback = any(item.confidence == "low" for item in alignments)
        section.full_arabic_text = next(
            (block.arabic_text for block in section.blocks if block.arabic_text),
            None,
        )
        for block in section.blocks:
            block.arabic_is_full_verse = section.arabic_fallback

    markdown = to_markdown(grouped, result, settings)
    return NotesDocument(markdown=markdown, structured=grouped.model_dump())
