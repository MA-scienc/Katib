# Sparse Threshold Calibration Procedure

**Goal:** set `sparse_accept` and `sparse_margin` (currently `0.0` → uncalibrated, so
no sparse placement ever happens) from **real transcript measurements**, not guesses.

**Status:** procedure only — no pipeline code changes. The calibration script below is
a *throwaway tool* you create when ready (`scripts/calibrate_sparse.py`); it does not
touch the anchoring module. Run it, read the numbers, set two config values, delete it.

---

## 0. What the two thresholds mean

In `place_quotes` (anchor.py:282-325), with `use_dense_fallback=False`, a quote is
accepted by the **sparse path** only if BOTH hold on the scoped window search:

```
top_score  >= config.sparse_accept           # the winning verse is "good enough"
top - 2nd  >= config.sparse_margin            # it beats the runner-up clearly
AND config.sparse_thresholds_calibrated       # i.e. BOTH values > 0.0
```

So calibration = find a `sparse_accept` / `sparse_margin` pair that **accepts the
known-correct placements** and **rejects the known-wrong ones**, with the threshold set
in the gap between the two groups. Bias toward the **higher** end of the gap — a missed
anchor is acceptable, a wrong verse number is not.

**Important scale note:** BM25 / fused scores are **unnormalized and collection- and
query-length-dependent**. A threshold calibrated here is valid for THIS collection and
roughly this style of fragment. Re-check it after any re-ingest, and after you have 2–3
lessons rather than one.

---

## 1. Capture the real `spans` (the calibration input)

You need the exact `spans` list the transcriber produced for the Ali-'Imran 160–164
lesson (the one behind `result.md`). The score table is only meaningful against the
real recited fragments.

Easiest path: in the run that produced `result.md`, dump the spans the orchestrator fed
to `anchor_lesson` to a file, e.g. `LocalDev/storage/spans_aliimran_160_164.json`:

```json
{"spans": [
  {"type": "commentary", "text": "dekhte hain tafseer ayat Al-Imran", "spoken_ayah_number": null},
  {"type": "ayah_quote", "text": "In yansurkumullahu fala ghaliba lakum", "spoken_ayah_number": null},
  ...
]}
```

If you cannot re-capture them, reconstruct the `ayah_quote` fragments from `result.md`
(every transliteration heading + every `⚠️ Unplaced quote` fragment). The labels in §2
already list them.

---

## 2. Ground-truth labels for this lesson *(verified against the JSONL)*

Each recited fragment and the verse it SHOULD map to. `OUT` = must stay unanchored
(negative test). Window from LOCATE is Surah 3, center ≈ 162, `search_window=15` →
**[147, 177]**.

| # | fragment (as recited) | true key | note |
|---|---|---|---|
| P1 | In yansurkumullahu fala ghaliba lakum | 3:160 | placed today ✓ |
| P2 | wa in yakhzulkum faman zallazi yansurukum min ba'dihi | 3:160 | ✓ |
| P3 | wa 'alallahi falyatawakkalil-mu'minoon | 3:160 | ✓ |
| P4 | Wa ma kana linabiyyin an yaghulla | 3:161 | ✓ |
| P5 | wa may-yaghlul ya'ti bima ghalla yawmal-qiyamah | 3:161 | ✓ |
| P6 | summa tuwaffa kullu nafsim ma kasabat wahum la yuzlamoon | 3:161 | ✓ |
| P7 | afamanittaba'a ridwanallahi kamam ba'a bisakhatim-minallahi | 3:162 | ✓ |
| P8 | wa ma'wahu jahannamu wa bi'sal-maseer | 3:162 | ✓ |
| P9 | hum darajatun 'indallah | 3:163 | ✓ |
| P10 | wallahu baseerum-bima ya'maloon | 3:163 | ✓ |
| P11 | Laqad mannallahu 'alal-mu'mineena | 3:164 | ✓ |
| P12 | iz ba'asa feehim rasoolam | 3:164 | ✓ |
| P13 | yatloo 'alayhim aayatihi | 3:164 | ✓ |
| P14 | wayu'allimuhumul-kitaba wal-hikmata | 3:164 | ✓ |
| P15 | wa in kanoo min qablu lafee dalalim-mubeen | 3:164 | ✓ |
| **F1** | kamam ba'a bisakhatim-minallahi | 3:162 | **failed** — m/n spelling vs DB `kaman baa bisakhatin` |
| **F2** | wayuzakkeehim | 3:164 | **failed** — single word; see §5 (token guard, not thresholds) |
| **N1** | walikullin darajatum-mimma 'amiloo | **OUT (6:132)** | cross-ref to Surah An'am — must NOT anchor in this lesson |
| **N2** | jise hum hakim banayein agar uska ghar na ho... | **OUT (hadith)** | mistagged commentary — must NOT anchor |

Positives **P1–P15** define the "must-accept" score band. **N1, N2** define the
"must-reject" band (note N1 may weakly hit 3:163 via the shared word *darajat* — that is
exactly the false-positive the **margin** must defeat). **F1** is the calibration
target. **F2** is a separate guard issue (§5).

---

## 3. The calibration script (create as `scripts/calibrate_sparse.py` when ready)

Uses the **real production scoring path** (`locate_range` + `scoped_search`) so the
numbers match runtime exactly. Sparse-only (`dense_model=None`).

```python
import json, os
from pathlib import Path
from qdrant_client import QdrantClient
from fastembed import SparseTextEmbedding

from katib.anchoring.config import AnchorConfig
from katib.anchoring.models import parse_spans
from katib.anchoring.anchor import locate_range
from katib.anchoring.retrieval import scoped_search, build_window_filter
from katib.anchoring.surah_lengths import get_surah_lengths

ROOT = Path(__file__).resolve().parents[1]
SPANS = json.loads((ROOT / "LocalDev/storage/spans_aliimran_160_164.json").read_text("utf-8"))["spans"]

# true label per ayah_quote fragment text (substring match is fine); OUT = must not anchor
LABELS = {
    "In yansurkumullahu": "3:160", "yakhzulkum": "3:160", "falyatawakkalil": "3:160",
    "linabiyyin an yaghulla": "3:161", "yaghlul ya'ti": "3:161", "tuwaffa kullu nafsim": "3:161",
    "afamanittaba'a": "3:162", "ma'wahu jahannamu": "3:162",
    "hum darajatun": "3:163", "baseerum-bima": "3:163",
    "Laqad mannallahu": "3:164", "ba'asa feehim": "3:164", "yatloo 'alayhim": "3:164",
    "yu'allimuhumul-kitaba": "3:164", "kanoo min qablu": "3:164",
    "kamam ba'a bisakhatim": "3:162",        # F1
    "wayuzakkeehim": "3:164",                # F2 (single word)
    "walikullin darajatum": "OUT",           # N1 (6:132)
    "jise hum hakim": "OUT",                 # N2 (hadith)
}

def label_for(text):
    for key, val in LABELS.items():
        if key.lower() in text.lower():
            return val
    return "?"

def score(p): return float(getattr(p, "score", 0.0) or 0.0)
def vkey(p):  return (getattr(p, "payload", {}) or {}).get("verse_key")

# --- deps (mirror scripts/qdrant_ingest.py env loading) ---
# load QDRANT_ENDPOINT_URL + secret as the ingest script does, then:
client = QdrantClient(url=os.environ["QDRANT_ENDPOINT_URL"].strip(' "\''),
                      api_key=os.environ["QDRANT_API_KEY"])
sparse = SparseTextEmbedding("Qdrant/bm25")
cfg = AnchorConfig()  # sparse thresholds 0.0 — we are measuring, not gating

spans = parse_spans(SPANS)
loc = locate_range(spans, client, None, sparse, get_surah_lengths(), cfg)
print(f"LOCATE: surah={loc.surah_id} window=[{loc.start},{loc.end}] confidence={loc.confidence}")
flt = build_window_filter(loc.surah_id, loc.start, loc.end)

print(f"{'label':>6} {'true':>7} {'pred':>7} {'top':>8} {'2nd':>8} {'margin':>8}  correct  fragment")
rows = []
for s in spans:
    if s.type != "ayah_quote": continue
    pts = scoped_search(client, None, sparse, s.text, flt, cfg)
    top = score(pts[0]) if pts else 0.0
    sec = score(pts[1]) if len(pts) > 1 else 0.0
    pred = vkey(pts[0]) if pts else None
    true = label_for(s.text)
    ok = (true != "OUT" and pred == true)
    rows.append((true, pred, top, sec, top - sec, ok, s.text))
    print(f"{true:>6} {str(true):>7} {str(pred):>7} {top:8.4f} {sec:8.4f} {top-sec:8.4f}  {str(ok):>5}  {s.text[:48]}")

pos = [r for r in rows if r[0] not in ("OUT", "?") and r[1] == r[0]]
neg = [r for r in rows if r[0] == "OUT"]
if pos:
    print(f"\nPOSITIVES  min top={min(r[2] for r in pos):.4f}  min margin={min(r[4] for r in pos):.4f}")
if neg:
    print(f"NEGATIVES  max top={max(r[2] for r in neg):.4f}  max margin={max(r[4] for r in neg):.4f}")
```

---

## 4. Read the table → choose the thresholds

From the printed summary:

```
sparse_accept  ≈  a value ABOVE (max negative top)    and BELOW (min positive top)
sparse_margin  ≈  a value ABOVE (max negative margin) and BELOW (min positive margin)
```

- Pick a point **in the gap, biased upward** (closer to the negatives' ceiling) so the
  system fails closed. Example: if positives' min top is 8.1 and negatives' max top is
  3.2, set `sparse_accept` around 5–6, not 8.0 (leave headroom for other lessons).
- If the bands **overlap** (a negative scores as high as a positive), do NOT pick a
  middle value — that would admit a wrong anchor. Either keep sparse disabled and rely
  on containment, or enable the **dense fallback** (calibrate `hybrid_accept`/
  `hybrid_margin` the same way) so meaning disambiguates the spelling-variant case (F1).

---

## 5. What calibration will and won't fix

- **Will fix F1** (`kamam ba'a bisakhatim-minallahi` → 3:162): a 4-token phrase that
  scores well in-window once sparse is allowed to place. This is the main win.
- **Will NOT fix F2** (`wayuzakkeehim` → 3:164): it is a **single word**, disqualified
  from the containment path by `min_fragment_tokens=2` BEFORE scoring, and the sparse
  path alone on one word is risky. Within the scoped window it is unique to 3:164, so it
  is *safe* to place — but that requires a **separate** decision: allow single-token
  fragments through when the window makes them unique. Track that independently; do not
  lower `min_fragment_tokens` globally just to catch it.
- **Must stay OUT regardless of thresholds:** N1 (6:132, Surah An'am cross-reference)
  and N2 (hadith). If any threshold choice would anchor these, the choice is wrong.

---

## 6. Validate, then set the values

1. Re-run the script with your candidate `sparse_accept`/`sparse_margin` applied to
   `cfg` and assert: every P-row accepts to its true key, F1 accepts to 3:162, N1/N2
   stay unanchored.
2. Set the values via the env-backed settings from the FORMATTER plan
   (`anchor_sparse_accept`, `anchor_sparse_margin`) — NOT by editing `AnchorConfig`
   defaults, which must stay `0.0` (uncalibrated) so a fresh deploy fails closed until
   calibrated.
3. Re-run the full lesson; confirm `result.md` no longer drops the in-window re-quotes
   and the review-note noise (separate fix) is the only thing left.
4. Repeat §1–§4 on **one or two more lessons** before trusting the numbers in
   production; widen the thresholds only if a new lesson's correct placements fall below
   the current `accept`.

---

## 7. Separate from this: the review-note hygiene issue

Calibration fixes *placement*. It does **not** fix the leakage of LOCATE voting
diagnostics (`quote N: sparse LOCATE result was empty or ambiguous`, anchor.py:70 →
:506) and the repeated inline `sparse thresholds are uncalibrated` into the user-facing
notes. That is a separate, presentation-only change (suppress LOCATE voting notes on
success; emit the uncalibrated state as one banner/log). Do it independently of these
threshold values.
```
