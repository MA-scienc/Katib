from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

import katib.anchoring.anchor as anchor_module
from katib.anchoring.anchor import Location, validate_sequence
from katib.anchoring.config import AnchorConfig
from katib.anchoring.models import AnchorResult, Segment, parse_spans
from katib.anchoring.normalize import normalize
from katib.anchoring.retrieval import fragment_contain_score
from katib.anchoring.surah_lengths import SURAH_LENGTHS, get_surah_lengths
from tests.conftest import StaticScrollClient, make_hit


class UnusedSparseModel:
    def embed(self, _: list[str]) -> list[object]:
        raise AssertionError("scoped_search should be monkeypatched in algorithm tests")


def install_search(
    monkeypatch: pytest.MonkeyPatch,
    hits: dict[str, list[SimpleNamespace]],
) -> None:
    def fake_search(
        _client: object,
        _dense_model: object,
        _sparse_model: object,
        fragment: str,
        _flt: object,
        _config: AnchorConfig,
    ) -> list[SimpleNamespace]:
        return hits.get(fragment, [])

    monkeypatch.setattr(anchor_module, "scoped_search", fake_search)


def test_normalize_and_containment_are_spacing_invariant() -> None:
    assert normalize("Qaa'im, GHAIR!") == "kaim gair"
    assert fragment_contain_score("ya bani israeela", "Yaa Bani-Israaeela uzkuru") == 1.0
    assert fragment_contain_score("abc", "xyz") == 0.0


def test_surah_lengths_are_complete() -> None:
    assert len(SURAH_LENGTHS) == 114
    assert SURAH_LENGTHS[2] == 286
    assert sum(SURAH_LENGTHS.values()) == 6236
    copy = get_surah_lengths()
    copy[2] = 1
    assert SURAH_LENGTHS[2] == 286


def test_parse_spans_rejects_malformed_input() -> None:
    with pytest.raises(ValueError):
        parse_spans({"spans": []})
    with pytest.raises(ValidationError):
        parse_spans([{"type": "commentary", "text": "  "}])
    with pytest.raises(ValidationError):
        parse_spans([{"type": "ayah_quote", "text": "quote", "spoken_ayah_number": 287}])


def test_golden_lesson_and_commentary_passthrough(
    monkeypatch: pytest.MonkeyPatch,
    window_records: list[SimpleNamespace],
) -> None:
    first = "Ya bani israeela uzkuro ni'mati allati"
    second = "Wa aminu bima anzaltu musaddiqan"
    install_search(
        monkeypatch,
        {
            first: [make_hit(40, 2.0), make_hit(140, 1.0)],
            second: [make_hit(41, 2.0), make_hit(141, 1.0)],
        },
    )
    spans = [
        {"type": "ayah_quote", "text": first},
        {"type": "commentary", "text": "Israeel Yaqoob AS ka laqab hai."},
        {"type": "ayah_quote", "text": second},
    ]

    result = anchor_module.anchor_lesson(
        spans,
        StaticScrollClient(window_records),
        dense_model=None,
        sparse_model=UnusedSparseModel(),
        config=AnchorConfig(fetch_full_range=False),
    )
    validated = AnchorResult.model_validate(result)

    assert validated.anchor_confidence == "high"
    assert validated.lesson_range is not None
    assert (validated.lesson_range.start_ayah, validated.lesson_range.end_ayah) == (40, 41)
    assert [segment.type for segment in validated.segments] == [
        "verse",
        "commentary",
        "verse",
    ]
    assert validated.segments[1].text == "Israeel Yaqoob AS ka laqab hai."
    assert validated.segments[0].match_method == "containment"


def test_locate_rejects_distant_outlier(
    monkeypatch: pytest.MonkeyPatch,
    window_records: list[SimpleNamespace],
) -> None:
    quotes = ["quote forty", "quote forty one", "far collision"]
    install_search(
        monkeypatch,
        {
            quotes[0]: [make_hit(40, 3.0), make_hit(140, 1.0)],
            quotes[1]: [make_hit(41, 3.0), make_hit(141, 1.0)],
            quotes[2]: [make_hit(90, 3.0), make_hit(190, 1.0)],
        },
    )
    spans = [
        {"type": "ayah_quote", "text": quotes[0], "spoken_ayah_number": 40},
        {"type": "ayah_quote", "text": quotes[1], "spoken_ayah_number": 41},
        {"type": "ayah_quote", "text": quotes[2]},
    ]
    result = anchor_module.anchor_lesson(
        spans,
        StaticScrollClient(window_records),
        None,
        UnusedSparseModel(),
        config=AnchorConfig(fetch_full_range=False),
    )

    assert result["lesson_range"]["start_ayah"] == 40
    assert result["lesson_range"]["end_ayah"] == 41
    assert result["segments"][2]["type"] == "unanchored_quote"


def test_locate_fails_on_tied_surah_vote(
    monkeypatch: pytest.MonkeyPatch,
    window_records: list[SimpleNamespace],
) -> None:
    other_surah = make_hit(1, 2.0)
    other_surah.payload["surah_id"] = 3
    other_surah.payload["verse_key"] = "3:1"
    install_search(
        monkeypatch,
        {
            "first quote": [make_hit(40, 2.0), make_hit(41, 1.0)],
            "second quote": [other_surah, make_hit(2, 1.0)],
        },
    )
    result = anchor_module.anchor_lesson(
        [
            {"type": "ayah_quote", "text": "first quote"},
            {"type": "ayah_quote", "text": "second quote"},
        ],
        StaticScrollClient(window_records),
        None,
        UnusedSparseModel(),
        config=AnchorConfig(fetch_full_range=False),
    )

    assert result["anchor_confidence"] == "failed"
    assert result["lesson_range"] is None
    assert all(segment["needs_review"] for segment in result["segments"])


def test_uncalibrated_sparse_result_is_only_a_possible_key(
    monkeypatch: pytest.MonkeyPatch,
    window_records: list[SimpleNamespace],
) -> None:
    fragment = "words absent from every transliteration"
    install_search(
        monkeypatch,
        {fragment: [make_hit(45, 4.0), make_hit(46, 1.0)]},
    )
    result = anchor_module.anchor_lesson(
        [
            {
                "type": "ayah_quote",
                "text": fragment,
                "spoken_ayah_number": 45,
            },
            {"type": "ayah_quote", "text": fragment},
        ],
        StaticScrollClient(window_records),
        None,
        UnusedSparseModel(),
        config=AnchorConfig(fetch_full_range=False),
    )

    assert result["segments"][0]["type"] == "verse"
    assert result["segments"][1]["type"] == "unanchored_quote"
    assert result["segments"][1]["possible_verse_key"] == "2:45"
    assert result["segments"][1]["review_note"] == "sparse thresholds are uncalibrated"


def test_sequence_break_and_range_cap_are_fail_closed() -> None:
    location = Location(surah_id=2, start=35, end=65, confidence="high")
    segments = [
        Segment(
            order=index,
            type="verse",
            verse_key=f"2:{ayah}",
            surah_name="Al-Baqarah",
            quoted_fragment="quote",
            match_method="containment",
            match_score=1.0,
            needs_review=False,
        )
        for index, ayah in enumerate([50, 48, 51, 70])
    ]

    lesson_range, notes = validate_sequence(segments, location, AnchorConfig())

    assert lesson_range is not None
    assert (lesson_range.start_ayah, lesson_range.end_ayah) == (50, 51)
    assert segments[1].needs_review is True
    assert segments[3].needs_review is True
    assert any("backward jump 50->48" in note for note in notes)
    assert lesson_range.end_ayah - lesson_range.start_ayah + 1 <= 15


def test_empty_input_returns_valid_failed_result() -> None:
    result = anchor_module.anchor_lesson(
        [],
        client=object(),
        dense_model=None,
        sparse_model=object(),
    )
    validated = AnchorResult.model_validate(result)
    assert validated.anchor_confidence == "failed"
    assert validated.lesson_range is None


def test_out_of_surah_spoken_number_is_reported(
    monkeypatch: pytest.MonkeyPatch,
    window_records: list[SimpleNamespace],
) -> None:
    fragment = "Ya bani israeela uzkuro ni'mati allati"
    first_hit = make_hit(5, 3.0)
    second_hit = make_hit(6, 1.0)
    for hit in (first_hit, second_hit):
        hit.payload["surah_id"] = 1
        hit.payload["verse_key"] = f"1:{hit.payload['ayah_id']}"
        hit.payload["surah_name"] = "Al-Fatihah"
    short_surah_records = window_records[:7]
    for ayah, record in enumerate(short_surah_records, start=1):
        record.payload["surah_id"] = 1
        record.payload["ayah_id"] = ayah
        record.payload["verse_key"] = f"1:{ayah}"
        record.payload["surah_name"] = "Al-Fatihah"
    install_search(
        monkeypatch,
        {fragment: [first_hit, second_hit]},
    )
    result = anchor_module.anchor_lesson(
        [
            {"type": "ayah_quote", "text": fragment, "spoken_ayah_number": 200},
            {"type": "ayah_quote", "text": fragment},
        ],
        StaticScrollClient(short_surah_records),
        None,
        UnusedSparseModel(),
        config=AnchorConfig(fetch_full_range=False),
    )

    assert any("spoken ayah 200 is invalid for surah 1" in note for note in result["review_notes"])
