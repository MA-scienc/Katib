"""Report missing Roman Urdu values in Quran JSONL.

This detects obvious anomalies only. It cannot prove semantic alignment without
a trusted verse-by-verse reference dataset.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

DEFAULT_DATA_FILE = Path(__file__).resolve().parents[2] / "LocalDev" / "storage" / "quran_rag.jsonl"


def is_missing(value: Any) -> bool:
    text = str(value or "").strip().casefold()
    return not text or "not found" in text


def audit(path: Path) -> tuple[dict[int, list[int]], list[int]]:
    records: defaultdict[int, list[dict[str, Any]]] = defaultdict(list)
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            try:
                record = json.loads(line)
                records[int(record["surah"])].append(record)
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"invalid record at line {line_number}: {exc}") from exc

    missing: dict[int, list[int]] = {}
    final_missing: list[int] = []
    for surah_id, verses in sorted(records.items()):
        affected = [
            int(verse["ayah"]) for verse in verses if is_missing(verse.get("romanUrduTranslation"))
        ]
        if affected:
            missing[surah_id] = affected
        last_verse = max(verses, key=lambda verse: int(verse["ayah"]))
        if is_missing(last_verse.get("romanUrduTranslation")):
            final_missing.append(surah_id)
    return missing, final_missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", nargs="?", type=Path, default=DEFAULT_DATA_FILE)
    args = parser.parse_args()

    missing, final_missing = audit(args.jsonl)
    affected_verses = sum(len(ayahs) for ayahs in missing.values())
    print(f"Surahs with missing Roman Urdu: {list(missing)}")
    print(f"Missing verses: {affected_verses}")
    for surah_id, ayahs in missing.items():
        print(f"  {surah_id}: {ayahs}")
    print(f"Surahs with missing final ayah: {final_missing}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
