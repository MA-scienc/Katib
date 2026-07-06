from __future__ import annotations

from katib.formatting.alignment import align_fragment_to_arabic, juz_for_verse
from katib.formatting.config import NotesConfig

TRANSLIT_241 = (
    "Waaminoo bima anzaltu musaddiqan lima maAAakum wala takoonoo "
    "awwala kafirin bihi wala tashtaroo biayatee thamanan qaleelan "
    "waiyyaya faittaqooni"
)
ARABIC_241 = (
    "وَءَامِنُواْ بِمَآ أَنزَلۡتُ مُصَدِّقٗا لِّمَا مَعَكُمۡ "
    "وَلَا تَكُونُوٓاْ أَوَّلَ كَافِرِۭ بِهِۦۖ وَلَا تَشۡتَرُواْ "
    "بِـَٔايَٰتِي ثَمَنٗا قَلِيلٗا وَإِيَّـٰيَ فَٱتَّقُونِ"
)


def test_exact_phrase_slices_are_verbatim() -> None:
    cases = [
        ("wala takoonoo", (6, 8), "وَلَا تَكُونُوٓاْ"),
        ("wala tashtaroo", (11, 13), "وَلَا تَشۡتَرُواْ"),
        ("waiyyaya faittaqooni", (16, 18), "وَإِيَّـٰيَ فَٱتَّقُونِ"),
    ]
    for fragment, span, arabic in cases:
        result = align_fragment_to_arabic(fragment, TRANSLIT_241, ARABIC_241)
        assert result.confidence == "exact"
        assert result.translit_span == span
        assert result.arabic_slice == arabic
        assert result.arabic_slice in ARABIC_241


def test_alignment_fails_closed_for_ambiguous_short_and_mismatched_data() -> None:
    config = NotesConfig(align_accept=0.6, align_margin=0.15)
    repeated = align_fragment_to_arabic(
        "wala phrase",
        "wala phrase middle wala phrase",
        "ا ب ج د ه",
        config,
    )
    assert repeated.confidence == "low"
    assert align_fragment_to_arabic("wala", TRANSLIT_241, ARABIC_241).confidence == "low"
    assert (
        align_fragment_to_arabic(
            "wala takoonoo",
            TRANSLIT_241,
            f"{ARABIC_241} زائد",
        ).confidence
        == "low"
    )


def test_juz_boundaries() -> None:
    assert juz_for_verse("2:141") == 1
    assert juz_for_verse("2:142") == 2
    assert juz_for_verse("2:252") == 2
    assert juz_for_verse("2:253") == 3
    assert juz_for_verse("78:1") == 30
