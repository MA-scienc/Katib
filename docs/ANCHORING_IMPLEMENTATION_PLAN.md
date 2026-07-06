# Katib — Verse Anchoring Stage: Implementation Plan (handoff)

**Audience:** a coding agent implementing the anchoring stage from scratch, with
no prior context. Read this whole document before writing code.

**Status:** plan finalized after three review rounds. All facts marked *(verified)*
were checked against the live repo/data on 2026-06-06.

---

## 0. What you are building

A **deterministic, NO-LLM** stage that sits between two Gemini stages:

```
Audio → TranscriberAgent (Gemini) → AnchorAgent (THIS — pure code) → FormatterAgent (Gemini) → Notes
```

The lesson is an Islamic tafseer/dars in Roman-Urdu. The speaker recites Quranic
verses (Arabic, written as Roman transliteration) and explains them. Your job:
take the transcriber's tagged spans and pin each recited Quranic fragment to its
**exact verse_key**, then hand a structured result to the Formatter.

### Non-negotiable principles
- **No hallucinated anchors.** Retrieval *proposes*; structural rules *confirm*.
  When unsure → mark `needs_review`, never guess. A missed anchor is acceptable;
  a wrong verse number is not.
- **No LLM call anywhere in this module.**
- **Purely additive.** Do not modify the live transcription path
  (`katib/core/gemini_client.py`, `katib/api/routes.py`, the `ChatWindow` UI) or
  the Qdrant collection. Everything here is new files + dependency/doc edits.
- Only verses from **the lesson's own surah/range** get anchored. Hadith,
  cross-references, and opinion are commentary — passed through verbatim, never
  anchored.

### Governing facts about the input (confirmed with product owner)
1. Each lesson covers **5–15 consecutive ayahs from one surah**. Never scattered.
2. The confident "anchor" verse may appear **anywhere** in the transcript.
3. Ayah numbers are **usually not spoken**. If one is, capture it (gold), but
   never depend on it.
4. **Partial quotes are common** (a word, half a verse). Fragments must still place.
5. The tagger is imperfect: treat `ayah_quote` as a HINT, not truth. A commentary
   span may contain stray Arabic; an `ayah_quote` may actually be hadith.
6. Small input (1–3 files/job). Throughput irrelevant; extra Qdrant calls are fine.

---

## 1. Repo facts you must know *(verified)*

### 1.1 Qdrant collection (already built — DO NOT modify)
- Collection: **`quran_hybrid`**.
- Dense vector **`meaning_dense`**: 1024-dim, COSINE. Built at ingestion from
  `passage: {roman_urdu}\n{english}` using `intfloat/multilingual-e5-large`.
  **Query side must use the `"query: "` prefix** (E5 requirement).
- Sparse vector **`phonetic_sparse`**: BM25 (`Qdrant/bm25`), `Modifier.IDF` set on
  the collection. Built over the **transliteration** field.
- Point ID = `surah * 10000 + ayah` (deterministic).
- Payload per point:
  `verse_key` (e.g. `"2:255"`), `surah_id` (int), `ayah_id` (int),
  `surah_name` (str), `arabic_text`, `urdu_nastaliq`, `roman_urdu`,
  `english_translation`, `transliteration`.

### 1.2 CRITICAL data defect *(verified)* — drives the retrieval strategy
The `roman_urdu` payload (and therefore part of the **dense** vector) is
**unreliable**. In Surah 1 it is shifted +1 ayah (1:1's roman_urdu is actually
1:2's meaning; 1:7's is `"Roman Urdu translation not found"`). Across the dataset:
- **10 surahs** contain ≥1 missing roman_urdu entry: `[1, 2, 4, 10, 11, 17, 22,
  52, 79, 100]` (46 verses total).
- Only **2** (`1`, `100`) have a missing *final* ayah.
- `english_translation` and `transliteration` are correct everywhere checked.

**Consequence:** the dense vector is both meaning-based (wrong signal for matching
a recited *Arabic* fragment) and partly corrupt. **Locate and place quotes using
the SPARSE (BM25-over-transliteration) vector only.** Dense is an opt-in,
low-confidence fallback (`use_dense_fallback`, default `False`). Treat the
`roman_urdu` payload as untrusted; still pass it through, but the Formatter must
not present it as authoritative until a separate data fix lands.

### 1.3 Dependency floor *(verified)*
`query_points` / `Prefetch` / `FusionQuery` are the Qdrant **Query API**, added in
`qdrant-client` **1.10.0**. `requirements.txt` currently says `>=1.8.0` — too low.
Bump to `qdrant-client>=1.10.0` and add `fastembed>=0.2.6`. Requires **Qdrant
server ≥ 1.10**.

### 1.4 Prompt asset mechanism *(verified)*
`common/prompt_assets.py` resolves a prompt file as `{prompt_id}.{active_version}.md`
from `katib/prompts/manifest.json`. There is **no version registry to append to** —
to add a v2 you simply create the file and leave `active_version: "v1"` untouched.

### 1.5 Embedding models
`fastembed`: `TextEmbedding("intfloat/multilingual-e5-large")` (dense),
`SparseTextEmbedding("Qdrant/bm25")` (sparse). **Heavy** — must be loaded once as
singletons at FastAPI startup when wiring, never per-request. In THIS module they
are **injected as parameters**, never constructed.

---

## 2. Files to create

```
Katib/katib/anchoring/__init__.py        # public surface
Katib/katib/anchoring/config.py          # AnchorConfig (all thresholds)
Katib/katib/anchoring/models.py          # typed Span input + output models
Katib/katib/anchoring/normalize.py       # the single normalizer
Katib/katib/anchoring/surah_lengths.py   # hardcoded verified 114-length table
Katib/katib/anchoring/retrieval.py       # Qdrant query construction + containment
Katib/katib/anchoring/anchor.py          # LOCATE→SCOPE→PLACE→VALIDATE + anchor_lesson
Katib/tests/conftest.py                  # fixtures + fakes
Katib/tests/test_anchoring.py            # fast unit/algorithm tests (mocked)
Katib/tests/test_retrieval_contract.py   # real in-memory Qdrant contract test
Katib/katib/prompts/transcription_prompt.v2.md   # DORMANT, prompt text only
Katib/scripts/audit_translation_anomalies.py     # data anomaly scanner
docs/ANCHORING.md                        # activation/operational notes (not in prompt)
```

Edits: `requirements.txt` + `Katib/pyproject.toml` (dependency floors); add v2
file (leave `manifest.json` `active_version` = `"v1"`).

---

## 3. `config.py` — `AnchorConfig`

Pydantic `BaseModel`. All values are **starting points**; document each as
calibratable. No magic numbers anywhere else in the code.

```python
MAX_AYAH_GLOBAL = 286  # Al-Baqarah; global upper bound for a spoken ayah number

class AnchorConfig(BaseModel):
    # collection / vector names
    collection_name: str = "quran_hybrid"
    dense_vector_name: str = "meaning_dense"
    sparse_vector_name: str = "phonetic_sparse"

    # retrieval strategy (Finding #1): sparse-only by default
    use_dense_fallback: bool = False        # if True, fuse dense via RRF as low-confidence assist

    # search shape
    prefetch_limit: int = 15
    query_limit: int = 5
    scroll_page: int = 64                    # page size for window/context scroll pagination

    # LOCATE
    search_window: int = 15                  # ± ayahs around cluster center
    outlier_ayah_dist: int = 20              # discard candidate farther than this from median
    cluster_agreement_dist: int = 15         # spread to call LOCATE "high"
    min_dominance: int = 1                   # dominant surah votes must exceed runner-up by this

    # PLACE — sparse and containment are DIFFERENT SCALES; never compared to each other
    sparse_accept: float = 0.0               # 0.0 means uncalibrated; cannot create a trusted anchor
    sparse_margin: float = 0.0               # set both sparse values >0 after real-data calibration
    hybrid_accept: float = 0.0               # separate RRF scale; fallback remains needs_review
    hybrid_margin: float = 0.0
    containment_accept: float = 0.6          # min containment score (0..1) to accept
    containment_margin: float = 0.08         # best must beat 2nd-best by this; ties rejected (#2)
    min_fragment_chars: int = 6              # over-normalized short fragment can't win alone (#5)
    min_fragment_tokens: int = 2

    # VALIDATE
    max_lesson_span: int = 15
    sequence_slack: int = 2                  # slack around tight range for distant-outlier flag
    back_ref_slack: int = 1                  # permitted backward step in spoken order (#3)

    # optional strengthening (#3): unrecited in-range verses go to SEPARATE context_ayahs
    fetch_full_range: bool = True
```

---

## 4. `models.py` — typed I/O (Finding #7, #8)

**Input** (validate, don't trust raw dicts):

```python
SpanType = Literal["ayah_quote", "commentary"]

class Span(BaseModel):
    type: SpanType
    text: str                                # blank text is REJECTED (raises)
    spoken_ayah_number: Optional[int] = None # validated 1..MAX_AYAH_GLOBAL here; per-surah at anchor time

def parse_spans(raw: list[dict]) -> list[Span]:  # raises ValueError on malformed payload
    ...
```

- Reject blank/whitespace `text` outright (no "treat as commentary" coercion).
- `spoken_ayah_number`: validate global `1..286` at parse time; re-validate against
  the chosen surah's length during anchoring (out-of-surah spoken number is ignored
  with a `review_note`).
- `parse_spans` raises on a non-list / structurally broken payload (malformed Gemini
  output). Empty list → handled by `anchor_lesson` as `failed`.
- Notes-pipeline input is phrase-level: emit one `ayah_quote` span per naturally
  recited phrase, including consecutive recited phrases with no commentary between
  them. Multiple phrase spans may intentionally anchor to the same `verse_key`.

**Output** mirrors §6 below: `LessonRange`, `Segment` (all per-type fields
Optional + a `type` discriminator), `ContextAyah`, `AnchorResult`. `anchor_lesson`
returns a plain `dict`; provide the models so tests can `AnchorResult.model_validate(result)`.

---

## 5. Deterministic helpers

### 5.1 `surah_lengths.py` — hardcoded, verified table
Do **not** read `LocalDev/` at runtime (it won't exist in production). Hardcode the
table below *(verified: 114 surahs, sum = 6236 verses)*. Provide
`get_surah_lengths() -> dict[int,int]`, `surah_length(id) -> int`, and a
`derive_surah_lengths(jsonl_path)` helper used **for verification only** (never at
runtime).

```python
SURAH_LENGTHS = {
1:7,2:286,3:200,4:176,5:120,6:165,7:206,8:75,9:129,10:109,11:123,12:111,13:43,
14:52,15:99,16:128,17:111,18:110,19:98,20:135,21:112,22:78,23:118,24:64,25:77,
26:227,27:93,28:88,29:69,30:60,31:34,32:30,33:73,34:54,35:45,36:83,37:182,38:88,
39:75,40:85,41:54,42:53,43:89,44:59,45:37,46:35,47:38,48:29,49:18,50:45,51:60,
52:49,53:62,54:55,55:78,56:96,57:29,58:22,59:24,60:13,61:14,62:11,63:11,64:18,
65:12,66:12,67:30,68:52,69:52,70:44,71:28,72:28,73:20,74:56,75:40,76:31,77:50,
78:40,79:46,80:42,81:29,82:19,83:36,84:25,85:22,86:17,87:19,88:26,89:30,90:20,
91:15,92:21,93:11,94:8,95:8,96:19,97:5,98:8,99:8,100:11,101:11,102:8,103:3,104:9,
105:5,106:4,107:7,108:3,109:6,110:3,111:5,112:4,113:5,114:6,
}
```

### 5.2 `normalize.py` — ONE normalizer, used by query and containment
Order: lowercase → strip apostrophes → punctuation→space → variant map →
collapse doubled vowels → collapse whitespace.
- Variant map (small, documented): `dh→d, gh→g, kh→k, th→t, q→k`.
- Collapse doubled vowels: `aa→a, ii→i, uu→u, oo→o, ee→e`.
- **Do not** normalize the data in Qdrant (already ingested); only normalize the
  runtime **containment** comparison strings. The vector query uses the raw
  fragment (E5/BM25 handle variance).
- Because this map is lossy, containment results are **guarded** at the call site
  (`min_fragment_chars` / `min_fragment_tokens`) — see §6 PLACE.

### 5.3 `retrieval.py`

**`embed_query(dense_model, sparse_model, fragment)`** → `(dense_vec, sparse_indices, sparse_values)`.
Dense uses `f"query: {fragment}"`; sparse uses the raw `fragment`. Handle both
numpy (`.tolist()`) and plain-list embedder outputs.

**`build_window_filter(surah_id, start, end)`** → Qdrant `Filter`:
`surah_id == surah_id AND ayah_id in [start, end]`.

**`scoped_search(client, dense_model, sparse_model, fragment, flt, config)`** →
list of points (`.payload`, `.score`):
- **Sparse-only by default** (Finding #1): one `query_points` with a top-level
  sparse query, `using=config.sparse_vector_name`, `query_filter=flt`, `with_payload=True`,
  `limit=config.query_limit`.
- If `config.use_dense_fallback`: add a dense `Prefetch` and fuse with
  `FusionQuery(fusion=Fusion.RRF)`. Mark such placements lower-confidence.
- `match_method` for sparse-only placement is `"windowed_sparse"`.

**`fetch_window_verses(client, surah_id, start, end, config)`** and
**`fetch_range_context(client, surah_id, start, end, exclude_keys, config)`**
(Finding #6): use `client.scroll` with explicit `limit=config.scroll_page`, **follow
the returned `next_page_offset` until exhausted** (a ±15 window = up to 31 verses >
the default scroll limit of 10), then **sort by `ayah_id`**. `fetch_range_context`
returns only verses whose `verse_key` is not in `exclude_keys`.

**`fragment_contain_score(fragment, transliteration)` → float in [0,1]** (Finding #5):
- `nf = normalize(fragment).replace(" ", "")`, `nt = normalize(transliteration).replace(" ", "")`.
- if `nf in nt` → `1.0` (spacing-invariant substring).
- else **char-3-gram overlap coefficient**: `|A∩B| / min(|A|,|B|)` over 3-gram sets
  (containment-oriented; do NOT use word-level Jaccard — transliteration spacing is
  unstable). For strings shorter than 3 chars, fall back to substring test.

---

## 6. `anchor.py` — the algorithm

`anchor_lesson(spans, client, dense_model, sparse_model, surah_lengths, config) -> dict`.
First `spans = parse_spans(spans)` (typed). Each helper is independently unit-testable.

### Phase A — LOCATE (find surah + provisional window)
1. `quotes = [s for s in spans if s.type == "ayah_quote"]`. If none → `failed`.
2. For each quote: `scoped_search` **unscoped** (`flt=None`). Admit its top hit
   only when the fragment passes `locate_min_fragment_chars`, the top score is
   positive, and top1 strictly beats top2. Keep `(surah_id, ayah_id, score)`.
   Ambiguous or empty hits do not vote. Collect spoken numbers as priors.
3. **Cluster vote with deterministic tie handling (Finding #4):**
   - Count candidates per `surah_id`. Let `top` and `runner_up` be the two highest
     counts. If `top - runner_up < config.min_dominance` (i.e. a tie / weak
     dominance) → LOCATE is ambiguous: return confidence `low` only if a single
     surah is otherwise defensible, else `failed`. **Never pick arbitrarily.**
   - Within the dominant surah: `median` of its candidate ayahs; discard any
     candidate `> outlier_ayah_dist` from the median (rejects a lone far collision).
4. `center = median(surviving)`; provisional window
   `[center - search_window, center + search_window]` clamped to
   `1..surah_length`. If a `spoken_ayah_number` is valid for this surah and lands
   in-window, re-center the window on it.
5. Confidence: `high` if ≥2 surviving in-surah hits within `cluster_agreement_dist`
   **and** dominance is strict; `low` if only 1 usable quote / weak agreement;
   `failed` if no usable hit.
6. Conflicting spoken numbers (pointing at different surahs, or far apart) →
   downgrade to `low`/`failed` with a `review_note`.

### Phase B — SCOPE
`flt = build_window_filter(surah_id, start_window, end_window)`. All Phase-C
searches use it. `window_verses = fetch_window_verses(...)` once; reuse for
containment and context.

### Phase C — PLACE (each span, in transcript order)
- `commentary` span → emit `{order, type:"commentary", text, needs_review:False}`,
  untouched. (Never anchored — covers hadith/cross-ref/opinion, Finding test #5.)
- `ayah_quote` span → decide in this **exact order**:
  1. **Spoken number**: if `spoken_ayah_number` is valid for the surah and in
     window → anchor to it, `match_method="spoken_number"`, `score=1.0`.
  2. **Containment**: best vs second-best `fragment_contain_score` over
     `window_verses`. Accept iff `best ≥ containment_accept` **AND**
     `best - second ≥ containment_margin` (ties rejected, Finding #2) **AND** the
     normalized fragment passes `min_fragment_chars`/`min_fragment_tokens`
     (Finding #5). `match_method="containment"`.
  3. **Sparse vector**: top hit of scoped `scoped_search`. Accept iff both sparse
     thresholds are calibrated to positive values, `top ≥ sparse_accept`, and
     `top - top2 ≥ sparse_margin`.
     `match_method="windowed_sparse"`.
  4. Else → `unanchored_quote` + `needs_review:True`, attach the best available
     guess as `possible_verse_key` (untrusted), with its `match_score`.
- Sparse and containment scores live on **different scales** and are never compared
  to each other — they are independent acceptance gates with independent floors.

### Phase D — VALIDATE (Finding #3 — both checks)
1. Collect placed `(order, ayah_id)` for `type=="verse"` (parse ayah from
   `verse_key`).
2. **Distant-outlier check:** choose the largest deterministic cluster of trusted
   placements whose inclusive width is at most `max_lesson_span`. Mark trusted
   placements outside that cluster `needs_review`; they do not widen the range.
3. **Monotonic-sequence check (in spoken order):** walk anchored ayahs in
   transcript order. A step is allowed if it is non-decreasing, or a backward step
   ≤ `back_ref_slack` (teachers briefly revisit). A larger **backward jump** (e.g.
   `50, 48, 51` flags `48`) → `needs_review` + `review_note` on the offending
   verse. This catches sequences the outlier check misses.
4. Final `lesson_range = {surah_id, surah_name, start_ayah:lo, end_ayah:hi}` from
   trusted placements only (NOT the ±15 search window). If none remain, return
   `lesson_range=null`.
5. **Strengthening (if `fetch_full_range` and confidence is `high`):**
   `fetch_range_context(...)` for
   `[lo, hi]` excluding placed verse_keys → returned in a **separate top-level
   `context_ayahs` list**, each `type:"context_verse"`, `quoted_fragment:null`.
   **Never insert these into `segments`** — spoken segments contain only what was
   actually said (preserves no-hallucination guarantee, Finding #3).

### Failure behaviour
- LOCATE `failed` → every `ayah_quote` becomes `unanchored_quote`+`needs_review`
  (no `possible_verse_key`), commentary still passes through,
  `anchor_confidence="failed"`, `lesson_range=null`. **Never invent a range.**

---

## 7. Output schema (spec §3, revised)

```jsonc
{
  "lesson_range": { "surah_id": 2, "surah_name": "Al-Baqarah",
                    "start_ayah": 40, "end_ayah": 48 } ,   // or null on failure
  "anchor_confidence": "high",                              // "high" | "low" | "failed"
  "segments": [
    { "order": 0, "type": "verse", "verse_key": "2:40", "surah_name": "Al-Baqarah",
      "arabic_text": "...", "transliteration": "...", "english_translation": "...",
      "roman_urdu": "...", "quoted_fragment": "Ya bani israeela",
      "match_method": "windowed_sparse", "match_score": 0.93, "needs_review": false },
    { "order": 1, "type": "commentary", "text": "Israeel laqab hai Yaqoob AS ka...",
      "needs_review": false },
    { "order": 2, "type": "unanchored_quote", "quoted_fragment": "...",
      "possible_verse_key": "2:43", "match_score": 0.31, "needs_review": true }
  ],
  "context_ayahs": [                                        // unrecited in-range verses
    { "type": "context_verse", "verse_key": "2:42", "surah_name": "Al-Baqarah",
      "arabic_text": "...", "transliteration": "...", "english_translation": "...",
      "roman_urdu": "...", "quoted_fragment": null }
  ],
  "review_notes": ["span 7: backward jump 50→48 flagged"]
}
```

---

## 8. Tests

### 8.1 `tests/test_anchoring.py` — fast, offline
Mock at the **`scoped_search` seam** (monkeypatch `katib.anchoring.anchor.scoped_search`)
and mock `client.scroll` — do **not** build a stateful fake Qdrant (its nested
Pydantic models are brittle). Fixtures: fabricated Al-Baqarah 40–60 payloads with
plausible transliterations (include two verses sharing a prefix to test scoping).
Cover all spec test cases:
1. **Golden lesson** — known range; assert `lesson_range` exact, each recited verse
   correctly keyed, `anchor_confidence="high"`.
2. **Fragment placement** — a half-verse fragment lands on the right in-window verse.
3. **Outlier rejection** — inject a quote whose top hit is far (e.g. 2:90); assert
   LOCATE discards it, range unaffected.
4. **No spoken numbers** — strip all `spoken_ayah_number`; LOCATE still succeeds via
   clustering.
5. **Commentary passthrough** — a commentary span containing Arabic-looking words is
   NOT anchored; passes through verbatim.
6. **Sequence break (both kinds)** — (a) distant outlier flagged; (b) backward jump
   `50,48,51` flags `48`; neither widens the range.
7. **LOCATE failure** — garbage quotes → `anchor_confidence="failed"`, `lesson_range`
   null, no invented range.
Plus units: `normalize` (incl. variant map + vowel collapse), `fragment_contain_score`
(substring=1.0, spacing-invariance, short-fragment guard, tie rejection),
`surah_lengths` (len 114, `[2]==286`, sum 6236), `parse_spans` (blank text rejected,
out-of-range spoken number rejected, non-list payload raises, empty list → failed).
Validate every result with `AnchorResult.model_validate(...)`.

### 8.2 `tests/test_retrieval_contract.py` — real in-memory Qdrant, NEVER skipped (Finding #7)
Use `QdrantClient(":memory:")` with the **real** Qdrant model classes
(`VectorParams`, `SparseVectorParams`, `Modifier.IDF`, `Prefetch`, `SparseVector`,
`FusionQuery`, `Filter`, `Range`). Insert a handful of points with **deterministic
fake embedders** (hand-built dense vectors + sparse indices/values — no fastembed
download). Assert:
- `scoped_search` builds a valid query the real engine accepts (catches malformed
  filters/requests a MagicMock would silently swallow).
- the window `Filter` excludes out-of-window points.
- `fetch_window_verses` pagination returns all points in a >scroll_page window,
  sorted by `ayah_id`.
- competing dense/sparse points resolve as specified (sparse-only by default).

Runs under existing pytest config (`asyncio_mode=auto`, `testpaths=["tests"]`).

---

## 9. Prompt v2 (DORMANT) + docs

- Create `katib/prompts/transcription_prompt.v2.md` containing **only the prompt
  text** that instructs Gemini to emit the tagged spans JSON
  (`{"spans":[{"type","text","spoken_ayah_number"}]}`). **No operational notes
  inside the file** — anything in the .md becomes part of the model prompt
  (Finding #9).
- Leave `manifest.json` `active_version: "v1"` unchanged (no registry to edit,
  §1.4). The file sits ready but inactive.
- Put activation requirements in **`docs/ANCHORING.md`**: v2 activation needs Gemini
  **structured output** (`response_schema`) + **buffered** (non-streaming) parse +
  pydantic `Span` validation. The current streaming text path is not a reliable JSON
  contract. Also document the `roman_urdu` data defect (§1.2) and the model-singleton
  startup requirement (§1.5).

---

## 10. `scripts/audit_translation_anomalies.py` (Finding #5)
Scan the JSONL and report surahs where `roman_urdu` is missing/`"...not found"`,
plus surahs whose final ayah is missing. Expected output *(verified)*: 10 surahs
with ≥1 missing entry `[1,2,4,10,11,17,22,52,79,100]` (46 verses), 2 with a missing
final ayah `[1,100]`. **State clearly in the script docstring that this detects
anomalies only — it cannot prove semantic alignment without a trusted reference
dataset.** This scopes a later data re-ingest; it does not gate this module.

---

## 11. Dependency edits
- `Katib/requirements.txt`: change `qdrant-client>=1.8.0` → `>=1.10.0` (already lists
  `fastembed>=0.2.6`).
- `Katib/pyproject.toml` `dependencies`: add `qdrant-client>=1.10.0` and
  `fastembed>=0.2.6` (currently missing).

---

## 12. Explicitly OUT OF SCOPE (do not do here)
- JSONL re-ingestion / fixing the `roman_urdu` shift (separate data task, gated by
  §10 audit).
- ADK `SequentialAgent` wiring + loading fastembed/Qdrant singletons at FastAPI
  startup (document the requirement; don't wire it).
- Activating prompt v2 in the live route.

---

## 13. Acceptance / verification
- `cd Katib && python -m pytest tests/ -v` — all tests green, fast suite offline,
  the in-memory contract test runs (not skipped).
- No edits to `gemini_client.py`, `routes.py`, the `ChatWindow`, the Qdrant
  collection, or `manifest.json` `active_version`.
- `anchor_lesson` makes **zero LLM/generative-model calls**. Sparse embedding
  inference is required; dense embedding inference occurs only when explicitly enabled.
- A wrong verse number never appears with `needs_review:false`; uncertainty always
  surfaces as `needs_review` or `unanchored_quote`.
```
