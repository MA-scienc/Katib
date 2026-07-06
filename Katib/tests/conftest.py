from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def make_record(ayah_id: int, transliteration: str) -> SimpleNamespace:
    payload = {
        "verse_key": f"2:{ayah_id}",
        "surah_id": 2,
        "ayah_id": ayah_id,
        "surah_name": "Al-Baqarah",
        "arabic_text": f"arabic {ayah_id}",
        "transliteration": transliteration,
        "english_translation": f"English {ayah_id}",
        "roman_urdu": f"Roman Urdu {ayah_id}",
    }
    return SimpleNamespace(id=20000 + ayah_id, payload=payload)


def make_hit(ayah_id: int, score: float = 1.0, transliteration: str = "") -> SimpleNamespace:
    point = make_record(ayah_id, transliteration or f"verse {ayah_id}")
    point.score = score
    return point


@pytest.fixture
def window_records() -> list[SimpleNamespace]:
    transliterations = {
        40: "Ya bani israeela uzkuro ni'mati allati",
        41: "Wa aminu bima anzaltu musaddiqan",
        42: "Wa la talbisu alhaqqa bilbatili",
        43: "Wa aqimu alssalata wa atu alzzakata",
        44: "Atamuruna alnnasa bialbirri",
        45: "Wa istainu bialssabri wa alssalati",
        46: "Alladhina yazunnuna annahum mulaqu rabbihim",
        47: "Ya bani israeela uzkuru ni'mati",
        48: "Waittaqu yawman la tajzi nafsun",
        49: "Wa idh najjaynakum min ali firawna",
        50: "Wa idh faraqna bikumu albahra",
        51: "Wa idh waadna musa arbaeena laylatan",
        52: "Thumma afawna ankum",
        53: "Wa idh atayna musa alkitaba",
        54: "Wa idh qala musa liqawmihi",
        55: "Wa idh qultum ya musa",
        56: "Thumma baathnakum min badi mawtikum",
        57: "Wa zallalna alaykumu alghamama",
        58: "Wa idh qulna odkhulu hathihi alqaryata",
        59: "Fabaddala alladhina zalamu",
        60: "Wa idh istasqa musa liqawmihi",
    }
    return [make_record(ayah, text) for ayah, text in transliterations.items()]


class StaticScrollClient:
    def __init__(self, records: list[SimpleNamespace]) -> None:
        self.records = records

    def scroll(self, **_: object) -> tuple[list[SimpleNamespace], None]:
        return self.records, None
