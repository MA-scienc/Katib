from __future__ import annotations

from types import SimpleNamespace

from katib.formatting import format_notes
from katib.formatting.config import NotesConfig
from katib.formatting.models import EditorPlan, SourceSentence
from katib.formatting.sentences import reconstruct_plan
from tests.test_alignment import ARABIC_241, TRANSLIT_241


class FakeModels:
    def __init__(self, plan: EditorPlan | None = None, error: Exception | None = None):
        self.plan = plan
        self.error = error
        self.requests: list[str] = []

    async def generate_content(self, *, contents: str, **_: object):
        self.requests.append(contents)
        if self.error:
            raise self.error
        return SimpleNamespace(parsed=self.plan or EditorPlan())


class FakeLlm:
    def __init__(self, models: FakeModels):
        self.aio = SimpleNamespace(models=models)


def anchor_result() -> dict:
    return {
        "lesson_range": {
            "surah_id": 2,
            "surah_name": "Al-Baqarah",
            "start_ayah": 41,
            "end_ayah": 41,
        },
        "anchor_confidence": "high",
        "segments": [
            {
                "order": 0,
                "type": "verse",
                "verse_key": "2:41",
                "surah_name": "Al-Baqarah",
                "arabic_text": ARABIC_241,
                "transliteration": TRANSLIT_241,
                "english_translation": "trusted",
                "roman_urdu": "DO NOT RENDER",
                "quoted_fragment": "wala takoonoo",
                "needs_review": False,
            },
            {
                "order": 1,
                "type": "commentary",
                "text": "Aur na tum kaafir hojao. Yeh pehli wazahat hai.",
                "needs_review": False,
            },
            {
                "order": 2,
                "type": "verse",
                "verse_key": "2:41",
                "surah_name": "Al-Baqarah",
                "arabic_text": ARABIC_241,
                "transliteration": TRANSLIT_241,
                "quoted_fragment": "wala tashtaroo",
                "needs_review": True,
                "review_note": "check this phrase",
            },
            {
                "order": 3,
                "type": "commentary",
                "text": "Aur meri aayaton ko mat becho.",
                "needs_review": False,
            },
        ],
        "context_ayahs": [],
        "review_notes": ["teacher said the reference quickly"],
    }


async def test_formatter_groups_phrases_and_reconstructs_ids_verbatim() -> None:
    models = FakeModels(
        EditorPlan(
            translation_id=0,
            bullets=[{"id": 1, "children": []}],
        )
    )
    document = await format_notes(anchor_result(), FakeLlm(models))
    assert document.markdown.count("## Ayat 41") == 1
    assert "### wala takoonoo" in document.markdown
    assert "### wala tashtaroo" in document.markdown
    assert "Aur na tum kaafir hojao." in document.markdown
    assert "DO NOT RENDER" not in document.markdown
    assert "teacher said the reference quickly" in document.markdown
    assert "check this phrase" in document.markdown
    assert all(ARABIC_241 not in request for request in models.requests)
    assert all(TRANSLIT_241 not in request for request in models.requests)


async def test_llm_error_falls_back_without_dropping_commentary() -> None:
    models = FakeModels(error=RuntimeError("offline"))
    document = await format_notes(anchor_result(), FakeLlm(models))
    assert "Aur na tum kaafir hojao." in document.markdown
    assert "Yeh pehli wazahat hai." in document.markdown


async def test_low_alignment_uses_full_verse_once() -> None:
    result = anchor_result()
    result["segments"][0]["quoted_fragment"] = "wala"
    document = await format_notes(result, FakeLlm(FakeModels()))
    assert document.markdown.count(ARABIC_241) == 1
    assert "poora verse - reference" in document.markdown


async def test_null_range_renders_verse_as_unverified_without_ayat_header() -> None:
    result = anchor_result()
    result["lesson_range"] = None
    result["anchor_confidence"] = "low"
    document = await format_notes(result, FakeLlm(FakeModels()))
    assert "## Ayat" not in document.markdown
    assert "Verses could not be anchored" in document.markdown
    assert "Possibly 2:41, unverified" in document.markdown


def test_invalid_duplicate_and_unassigned_ids_are_lossless() -> None:
    sentences = [
        SourceSentence(id=0, text="Tarjuma.", start=0, end=8),
        SourceSentence(id=1, text="Wazahat.", start=9, end=17),
        SourceSentence(id=2, text="Mazeed baat.", start=18, end=29),
    ]
    translation, bullets, ungrouped = reconstruct_plan(
        sentences,
        EditorPlan(
            translation_id=0,
            bullets=[
                {"id": 1, "children": [1, 99]},
                {"id": 99, "children": []},
            ],
        ),
    )
    assert translation == "Tarjuma."
    assert [bullet.text for bullet in bullets] == ["Wazahat."]
    assert [bullet.text for bullet in ungrouped] == ["Mazeed baat."]


async def test_english_reference_is_off_by_default_and_opt_in() -> None:
    result = anchor_result()
    hidden = await format_notes(result, FakeLlm(FakeModels()))
    shown = await format_notes(
        result,
        FakeLlm(FakeModels()),
        NotesConfig(show_english_reference=True),
    )
    assert "English reference" not in hidden.markdown
    assert "English reference: trusted" in shown.markdown


async def test_title_uses_full_lesson_range_across_juz_boundary() -> None:
    result = anchor_result()
    result["lesson_range"]["start_ayah"] = 141
    result["lesson_range"]["end_ayah"] = 142
    result["segments"][0]["verse_key"] = "2:141"
    result["segments"][0]["quoted_fragment"] = "garbled"
    result["segments"][2]["verse_key"] = "2:142"
    result["segments"][2]["quoted_fragment"] = "garbled"
    document = await format_notes(result, FakeLlm(FakeModels()))
    assert "# Surah Al-Baqarah - Juz 1-2" in document.markdown
    assert "_Juz 1_" in document.markdown
    assert "_Juz 2_" in document.markdown
