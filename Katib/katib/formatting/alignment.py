"""Deterministic transliteration-to-Arabic alignment and Juz lookup."""

from __future__ import annotations

import re
from dataclasses import dataclass

from katib.anchoring.normalize import normalize
from katib.formatting.config import NotesConfig

_TOKEN = re.compile(r"\S+")

# Canonical first ayah of each Juz.
JUZ_STARTS: tuple[tuple[int, int], ...] = (
    (1, 1),
    (2, 142),
    (2, 253),
    (3, 93),
    (4, 24),
    (4, 148),
    (5, 82),
    (6, 111),
    (7, 88),
    (8, 41),
    (9, 93),
    (11, 6),
    (12, 53),
    (15, 1),
    (17, 1),
    (18, 75),
    (21, 1),
    (23, 1),
    (25, 21),
    (27, 56),
    (29, 46),
    (33, 31),
    (36, 28),
    (39, 32),
    (41, 47),
    (46, 1),
    (51, 31),
    (58, 1),
    (67, 1),
    (78, 1),
)


@dataclass(frozen=True)
class AlignResult:
    arabic_slice: str | None
    translit_span: tuple[int, int] | None
    confidence: str
    score: float = 0.0


def _normalized_tokens(value: str) -> list[str]:
    return normalize(value).split()


def align_fragment_to_arabic(
    quoted_fragment: str,
    verse_translit: str,
    verse_arabic: str,
    config: NotesConfig | None = None,
) -> AlignResult:
    """Return a confirmed verbatim Arabic slice, or fail closed."""

    settings = config or NotesConfig()
    fragment_tokens = _normalized_tokens(quoted_fragment)
    translit_tokens = _normalized_tokens(verse_translit)
    size = len(fragment_tokens)
    count = len(translit_tokens)
    if size < settings.align_min_tokens or size > count:
        return AlignResult(None, None, "low")

    scored: list[tuple[float, int]] = []
    for start in range(count - size + 1):
        window = translit_tokens[start : start + size]
        score = sum(left == right for left, right in zip(fragment_tokens, window)) / size
        scored.append((score, start))
    scored.sort(key=lambda item: (-item[0], item[1]))
    best_score, best_start = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0
    if (
        best_score < settings.align_accept
        or best_score - second_score < settings.align_margin
    ):
        return AlignResult(None, None, "low", best_score)

    arabic_matches = list(_TOKEN.finditer(verse_arabic))
    original_translit_matches = list(_TOKEN.finditer(verse_translit))
    if len(arabic_matches) != count or len(original_translit_matches) != count:
        return AlignResult(None, None, "low", best_score)

    end = best_start + size
    first = arabic_matches[best_start]
    last = arabic_matches[end - 1]
    return AlignResult(
        verse_arabic[first.start() : last.end()],
        (best_start, end),
        "exact",
        best_score,
    )


def parse_verse_key(verse_key: str) -> tuple[int, int]:
    surah, ayah = verse_key.split(":", maxsplit=1)
    return int(surah), int(ayah)


def juz_for_verse(verse_key: str) -> int:
    coordinate = parse_verse_key(verse_key)
    selected = 1
    for index, start in enumerate(JUZ_STARTS, start=1):
        if start <= coordinate:
            selected = index
        else:
            break
    return selected
