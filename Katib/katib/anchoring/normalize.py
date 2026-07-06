"""Transliteration normalization used only for deterministic containment."""

from __future__ import annotations

import re
import unicodedata

_APOSTROPHES = re.compile(r"['`\u2018\u2019\u02bc]")
_PUNCTUATION = re.compile(r"[^\w\s]", flags=re.UNICODE)
_WHITESPACE = re.compile(r"\s+")
_VARIANTS = (("dh", "d"), ("gh", "g"), ("kh", "k"), ("th", "t"), ("q", "k"))
_DOUBLED_VOWELS = (("aa", "a"), ("ii", "i"), ("uu", "u"), ("oo", "o"), ("ee", "e"))


def normalize(value: str) -> str:
    """Normalize common Roman transliteration variants.

    This mapping is intentionally lossy. Callers must apply minimum fragment
    length and uniqueness checks before trusting a containment match.
    """

    text = unicodedata.normalize("NFKD", value).casefold()
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = _APOSTROPHES.sub("", text)
    text = _PUNCTUATION.sub(" ", text)
    for source, target in _VARIANTS:
        text = text.replace(source, target)
    for source, target in _DOUBLED_VOWELS:
        while source in text:
            text = text.replace(source, target)
    return _WHITESPACE.sub(" ", text).strip()
