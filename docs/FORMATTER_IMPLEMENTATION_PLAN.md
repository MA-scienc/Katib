# Katib — Formatter (Notes) Stage + Pipeline Wiring: Implementation Plan (handoff)

**Audience:** a coding agent implementing the note-formatting stage and wiring the
full workflow, with no prior context. Read this whole document before writing code.
It is the companion to `ANCHORING_IMPLEMENTATION_PLAN.md` — read that first; this
stage consumes the anchoring stage's output.

**Status:** finalized 2026-06-06 after twelve review rounds, against a real gold-standard
notes sample and the live data. Facts marked *(verified)* were checked against the
repo/dataset.

---

## 0. What you are building

```
Audio → TranscriberAgent (Gemini) → AnchorAgent (pure code) → FormatterAgent (Gemini+code) → NOTES
        \________________________ pipeline wiring + API/UI delivery ____________________________/
```

1. **FormatterAgent** — turns the anchored result into Roman-Urdu lesson notes matching
   the existing hand-made format (§1).
2. **Pipeline wiring + delivery** — run the three stages end-to-end and surface the
   transcript **and** notes in the existing web UI **without breaking `/api/analyse`**.

### Locked product decisions
- **Language:** Roman-Urdu, the teacher's own wording preserved (cleaned/de-duplicated,
  not translated).
- **Structure:** canonical ascending `Ayat N` sections; phrase blocks within each verse
  in spoken order.
- **Verse text source:** anchored Qdrant payload only. The LLM never writes scripture.
- **Arabic display:** per-phrase matched portion (§2).
- **Chrome:** keep `Ayat N` + `Surah X — Juz N`; drop `Page | N` / `[Type here]`.
- **Delivery:** same screen, transcript then notes; markdown + `.md` download.

### Non-negotiable principles
- **No fabricated religious content.** The LLM is an *editor that selects and orders the
  teacher's sentences by ID* (§5.2) — it does not author text. All rendered prose is
  reconstructed **verbatim** from transcript sentences.
- **The notes editor LLM never receives or emits scripture (Finding #4).** It is given
  only the teacher's commentary sentences (by ID) — never the anchored `arabic_text`,
  `transliteration`, or payload translations. All rendered scripture fields are supplied
  exclusively by deterministic code (§2). *(The transcriber LLM does process recited
  audio; this invariant is specifically about the formatting editor — it is unenforceable
  and meaningless applied to transcription.)*
- **Uncertainty stays visible** (§6): every `needs_review`, `review_note`,
  `unanchored_quote`, and low/failed confidence is rendered explicitly.

---

## 1. Target format (gold reference) *(verified against a real sample)*

```
SURAH BAQARAH / JUZ 1        <- title (computed); page chrome dropped

Ayat 41                      <- one section per ayah, ASCENDING
  Walaa takoono              <- phrase block: transliteration heading
    وَلَا تَكُونُوٓاْ ...      <- clean Arabic SLICE (from payload, §2)
    "Aur na Tum kaafir hojao..."   <- teacher's translation (verbatim transcript sentence)
    ● bullet (verbatim teacher sentence)
      ○ sub-bullet
  Walaa tashtaroo
    ...
Ayat 42
  ...
```

**Structure rules**
- A verse (`Ayat N`) holds **one or more phrase blocks**; the teacher recites a phrase,
  translates it, explains it, then moves on. All phrases of one ayah anchor to the same
  `verse_key` (partial quotes).
- Phrase block = transliteration heading + clean Arabic slice + teacher's Roman-Urdu
  translation line + bullet explanation (`●`/`○`), citations preserved verbatim
  (`( Muslim )`, `( Ibne katheer )`).
- The transcribed Arabic is garbled — replaced entirely by clean anchored Arabic.

**Cross-cutting requirement (transcriber side) — Finding #5.** The current
`transcription_prompt.v2.md:9` says "split a span whenever its type changes," which
merges consecutive recited phrases into one span. For phrase blocks, the spans prompt
(§7) MUST require **one `ayah_quote` per recited phrase**, splitting recited material at
natural phrase/pause boundaries even with no commentary between. Add contract tests
(§10). Reflect this in `ANCHORING_IMPLEMENTATION_PLAN.md` §2.1 (input is phrase-level).

---

## 2. Per-phrase Arabic alignment *(verified data facts)*

Payload per verse: `arabic_text`, `transliteration`, `english_translation` (trusted),
`roman_urdu` (UNTRUSTED, §3.1), `verse_key`, `surah_id`, `ayah_id`, `surah_name`.

- **Arabic and transliteration are token-aligned 1:1 for 94.0% of verses** (5,861/6,236);
  the 375 exceptions are almost all off-by-one. *(verified)*

**`align_fragment_to_arabic(quoted_fragment, verse_translit, verse_arabic, config)
-> AlignResult(arabic_slice, translit_span, confidence)`** — pure code, LLM-free, exact:
1. Tokenize with the anchoring `normalize`. `F = norm(fragment).split()` (len `m`);
   `T = norm(verse_translit).split()` (len `n`). If `m < config.align_min_tokens`
   (default `2`) or `m > n` → `confidence="low"`. A 1-token fragment like `wala` is
   never trusted for slicing (Finding #1).
2. For each start `s` in `0 .. n-m` (inclusive), window `T[s:s+m]`; `score(s) =
   (# k where T[s+k] == F[k]) / m`. Let `best` and `second` be the two highest scores by
   distinct start. **Accept ONLY if `best ≥ config.align_accept` (default `0.6`) AND
   `best - second ≥ config.align_margin` (default `0.15`).** A tie or near-tie — e.g. a
   phrase that repeats within the verse — yields `confidence="low"`: **fail closed,
   never silently pick the earliest occurrence** (Finding #1).
3. **Token span is zero-based half-open `[s*, s*+m)`** on the transliteration tokens.
   (For 2:41: `wala takoonoo` → `[6,8)`, `wala tashtaroo` → `[11,13)`, `waiyyaya
   faittaqooni` → `[16,18)`.)
4. **Arabic slice — verbatim substring via character offsets (Finding #4).** Only when
   `len(arabic_tokens) == n` (equal counts, the 94% path): walk `verse_arabic` to find
   the **character offset** where token `s*` begins and token `s*+m-1` ends, then slice
   the **original `verse_arabic` string** between them (preserves exact characters,
   diacritics, spacing). `confidence="exact"`.
5. **Unequal token counts, sub-threshold/near-tie score, or short fragment → no
   guessing.** `confidence="low"`. **Verse-level fallback (Finding #6):** if **any**
   block in a verse is low-confidence, the section renders the full clean `arabic_text`
   **once** under the `Ayat N` heading, **labeled `(poora verse — reference)`** (a
   reference, not necessarily the exact recited portion), and **every phrase block in
   that verse omits its per-phrase Arabic line** (keeping translit heading + translation
   + bullets). A block never shows a slice the alignment did not confirm — this removes
   the §5.4 inconsistency.

Acceptance for Arabic (replaces "byte-identical"): **every Arabic character in the
output originates unchanged from the anchored payload** — either a verbatim substring
(exact) or the verbatim full `arabic_text` (fallback).

**Juz header (Finding #7):** hardcode the canonical 30-Juz start `verse_key` table
(immutable, like surah lengths); compute Juz **per section** — a 5–15 ayah lesson can
cross a Juz boundary. The title shows the range (`Surah X — Juz N`, or `Juz N–M` when it
spans two), and any section whose Juz differs from the title carries its own per-section
Juz note. Verify the table against a trusted reference before shipping; never derive at
runtime.

---

## 3. Inputs & the untrusted-field constraint

### 3.0 Input — AnchorResult (anchoring spec §3)
`lesson_range | null`, `anchor_confidence ∈ {high,low,failed}`, ordered `segments`
(`verse` | `commentary` | `unanchored_quote`, each may carry `review_note`),
`context_ayahs`, `review_notes`.

### 3.1 CRITICAL: `roman_urdu` payload is UNTRUSTED *(verified)*
Defective (off-by-one / missing in 10 surahs). **Never render payload `roman_urdu`.**
The verse's Roman-Urdu meaning is the **teacher's own translation sentence** from the
transcript (§5.2). `english_translation` is a trusted optional reference (off by
default). The LLM never generates a translation.

---

## 4. Files to create / edit

```
# Formatter stage (new)
Katib/katib/formatting/__init__.py
Katib/katib/formatting/config.py          # NotesConfig (incl. align_accept, gating flags)
Katib/katib/formatting/models.py          # NotesDocument / VerseSection / PhraseBlock / Bullet(recursive)
Katib/katib/formatting/alignment.py       # align_fragment_to_arabic(...), juz lookup (§2)
Katib/katib/formatting/sentences.py       # deterministic sentence splitter (provenance IDs, §5.2)
Katib/katib/formatting/grouping.py        # AnchorResult -> VerseSections w/ PhraseBlocks
Katib/katib/formatting/llm_editor.py      # constrained Gemini: returns IDs only
Katib/katib/formatting/assembler.py       # sections + reconstructed verbatim prose -> markdown
Katib/katib/formatting/formatter.py       # format_notes(anchor_result, llm, config)
Katib/katib/prompts/notes_editor_prompt.v1.md
Katib/katib/prompts/transcription_spans_prompt.v1.md   # NEW prompt id (NOT a v2 of transcription_prompt)

# Pipeline wiring (new)
Katib/katib/pipeline/__init__.py
Katib/katib/pipeline/orchestrator.py      # Transcribe -> (emit transcript) -> Anchor -> Format
Katib/katib/app_state.py                  # LAZY, non-fatal notes deps (§8.1)

# Tests
Katib/tests/test_alignment.py
Katib/tests/test_formatting.py
Katib/tests/test_spans_prompt_contract.py # schema + consecutive-ayah_quote handling (§10)
Katib/tests/test_pipeline.py

# Edits
Katib/katib/config.py                     # add Qdrant settings to KatibSettings (Finding #6)
Katib/katib/api/routes.py                 # new POST /api/notes + readiness; /api/analyse UNCHANGED
Katib/katib/main.py                       # lifespan: do NOT hard-load notes deps
Katib/katib/prompts/manifest.json         # register notes_editor_prompt + transcription_spans_prompt; DO NOT change transcription_prompt.active_version
ChatWindow/src/...                        # buffered SSE client + render transcript+notes (§8.4)
docs/ANCHORING.md                         # Formatter operational notes
```

---

## 5. Architecture: deterministic skeleton + ID-only LLM editor

Code owns structure, ordering, all scripture, and all rendered prose (reconstructed
verbatim). The LLM only chooses/orders/groups sentence IDs.

```
async def format_notes(anchor_result, llm, config) -> NotesDocument   # async: Gemini client is async
  1. grouping.build_sections(anchor_result)        # pure code — VerseSection[] (ascending)
  2. for each PhraseBlock:
       sents = sentences.split(block.commentary_text)        # pure code
       plan  = await llm_editor.organize(sents)              # async Gemini call (§5.2)
       block.render = reconstruct(sents, plan)               # pure code — verbatim by ID
  3. for each PhraseBlock: align_fragment_to_arabic(...)      # pure code (§2)
  4. assembler.to_markdown(sections, anchor_result, config)  # pure code
```
`format_notes` and `llm_editor.organize` are **`async`** (Gemini's async client). Per-block
`organize` calls may be run concurrently with `asyncio.gather` (optional). Pure-code steps
stay synchronous.

### 5.1 `grouping.py` (pure, deterministic)
Walk `segments` in `order`: each `verse` opens/continues a **PhraseBlock** (carrying
`verse_key`, `quoted_fragment`, payload, `needs_review`, `review_note`); following
`commentary` attaches its text. Group PhraseBlocks by `verse_key` into **VerseSections**;
sort sections by `ayah_id` ascending; preserve phrase order within. Pre-verse commentary
→ leading intro block. `unanchored_quote` → its own flagged block. `context_ayahs` →
appendix.

### 5.2 `sentences.py` + `llm_editor.py` — provenance by ID (Finding #2)
- `sentences.split(text)` deterministically splits commentary into numbered records
  `[(id, text, start, end), ...]` storing **character offsets into the original
  transcript**, so prose is later copied as exact source substrings (Finding #9).
- `llm_editor.organize(sentences)` calls Gemini with **only** the numbered sentences,
  `temperature=0.0`, **structured output** returning IDs only:
  `{"translation_id": int | null, "bullets": [{"id": int, "children": [int]}]}`.
  The model orders/groups explanation sentences into bullets+sub-bullets and may mark
  the translation sentence. It must **assign every source ID** — it may NOT drop content
  as "filler" (schema validity cannot distinguish filler from teaching, Finding #2).
- **Canonicalize duplicates BEFORE planning (Finding #5).** Code builds a canonical map:
  any sentence whose normalized text exactly equals an earlier one collapses to that first
  canonical ID, and only canonical IDs are sent to the editor. `reconstruct` then verifies
  **every canonical (non-duplicate) source ID appears exactly once** across
  `translation_id` + bullets. **Unassigned canonical IDs** render in a trailing **"Mazeed"
  (ungrouped) sub-section** — never silently discarded. De-duplication is thus
  deterministic and up-front, not model omission.
- **Chunking (Finding #6).** If commentary exceeds `max_commentary_chars_per_call`, split
  at **deterministic** sentence boundaries (reproducible from the input alone) into chunks
  that **retain global sentence IDs** — never renumber per chunk. Plan each chunk, then
  **merge** the ID assignments and validate completeness across the FULL canonical id set
  (every canonical ID exactly once) after merging. **Exactly one translation per phrase
  block (multi-translation finding):** if more than one chunk returns a `translation_id`,
  keep the **earliest valid** one and demote the others back into bullets.
- Each rendered line is the **exact source substring** copied via the stored offsets;
  Markdown is escaped only at render time and never mutates the structured source
  (Finding #9). **On LLM error/empty → fallback:** `translation=None`, every sentence
  becomes a flat verbatim bullet. "Identified, not generated" is thus mechanical and
  lossless.

### 5.3 `models.py`
`Bullet { text: str, children: list[Bullet] }` (recursive — supports `●`/`○`, Finding
#11). `PhraseBlock { translit_heading, arabic_slice, arabic_is_full_verse: bool,
translation: str|None, bullets: list[Bullet], needs_review, review_note }`.
`VerseSection { ayah_id, verse_key, surah_name, blocks }`. `NotesDocument { markdown,
structured }`.

### 5.4 `assembler.py` (pure) — template
```markdown
# Surah {surah_name} — Juz {juz}
{LOW_OR_FAILED_BANNER?}

## Ayat {ayah_id}{REVIEW_BADGE}
{if section fell back: "> {full arabic_text}" + "  _(poora verse — reference)_"}

### {translit_heading}
{if NOT section fallback: "> {arabic_slice}"}     <!-- omitted entirely when section fell back -->

_{translation}_                <!-- omitted if None -->

- {bullet.text}
  - {child.text}
{REVIEW_NOTE_LINE?}            <!-- "> ⚠️ {review_note}" when present -->
```
- `REVIEW_BADGE` = `  ⚠️ _Reference needs checking_` when `needs_review`.
- `unanchored_quote` → `> {quoted_fragment}` + `⚠️ _Unplaced quote_` (+ `possibly
  {possible_verse_key}, unverified`).
- Appendix `### Is range mein jo aayaat recite nahi hueen` lists each `context_ayah`
  (full clean Arabic + transliteration), marked as context.
- **Footer `### Review notes`** renders every top-level `review_notes` entry verbatim
  (Finding #10). Per-segment `review_note`s render inline as above.
- LLM-derived text is inserted as plain text; headers/Arabic are built only by code.

---

## 6. Confidence & failure behaviour (Finding #10)
- `high` → full notes.
- `low` **with a range** → notes + banner `> ⚠️ Anchoring confidence LOW — verify verse
  references.`
- `failed` **or `lesson_range == null`** (including `low`+null) → **no `Ayat` headers**;
  banner `> ⚠️ Verses could not be anchored — references omitted.` Never invent a range.
  Render commentary normally, AND render any surviving `type="verse"` segments — anchoring
  returns reviewed verse segments even with a null range (`anchor.py:509`) — as **flagged
  unverified quote blocks** (`quoted_fragment` + `possibly {verse_key}, unverified` + ⚠️).
  **Never discard them** (Finding #5). `unanchored_quote` segments flagged the same way.
- Empty input → minimal document; never raise.
- `review_notes` are always rendered (even when otherwise high confidence).

---

## 7. Transcriber spans prompt — SEPARATE id, no version flip (Finding #1)
- Create a **new prompt id `transcription_spans_prompt`** (its own `v1.md`) containing
  the phrase-level spans instructions (move/adapt the content currently in
  `transcription_prompt.v2.md`, adding the one-`ayah_quote`-per-phrase rule from §1).
- Register it in `manifest.json`. **Leave `transcription_prompt.active_version` = `v1`**
  so `/api/analyse` (which loads the active `transcription_prompt`) is untouched.
- `/api/notes` loads `transcription_spans_prompt` explicitly.
- Transcription for notes uses a **buffered (non-streaming)** Gemini call with
  **structured output** (spans schema) + `parse_spans` validation. Malformed output →
  typed error → clean pipeline failure (not a 500).
- **`transcribe_to_spans()` owns the remote Gemini file lifecycle (Finding #7):** it
  uploads and deletes the remote file in its own `finally`, returning only the parsed
  spans. The route never sees the remote resource name.

---

## 8. Pipeline wiring + delivery

### 8.1 LAZY, non-fatal deps (`app_state.py`, `config.py`, `main.py`) — Finding #6, #7, #12
- Add to `KatibSettings` (env-backed) **with safe non-fatal defaults so settings
  construction at import never blocks app start or `/api/analyse` (Finding #2)**:
  `notes_enabled: bool = False`; `qdrant_endpoint_url: str | None = None`,
  `qdrant_api_key_name: str | None = None`, `qdrant_collection = "quran_hybrid"`; **and
  every anchor threshold that gates notes**, each defaulting to `0.0` / `False`:
  `anchor_sparse_accept`, `anchor_sparse_margin`, **`anchor_hybrid_accept`,
  `anchor_hybrid_margin`** (required when dense fallback is on — `anchor.py:286` reads
  them, **Finding #1**), and `anchor_use_dense_fallback = False`. These populate
  `AnchorConfig`; with the defaults `/api/notes` stays 503 until calibrated while
  everything else runs normally. Missing notes config must never affect `/api/analyse`.
- **Env loading & exact variable mapping (Findings #4 + env-mapping + launch-dir).** Build
  `Config.env_file` from an **absolute path rooted at `config.py`**, NOT a relative string
  — the service launches from `Katib/Katib` (`run.ps1`), so a relative `LocalDev/...`
  resolves to a nonexistent nested path *(verified)*:
  `env_file = (str(Path(__file__).resolve().parents[2] / "LocalDev/local-dev.env"),
  ".env")` (`parents[2]` is the repo root, which holds `LocalDev/`). The dev file mixes
  prefixes — `KATIB_GEMINI_API_KEY_NAME` is prefixed, but
  `QDRANT_ENDPOINT_URL` and `QDRANT_API_KEY_NAME` are **unprefixed** *(verified)* — so
  give the new fields explicit aliases via **`Field(validation_alias=AliasChoices(...))`**
  (assigning `AliasChoices` as a plain `alias` is invalid):
  `qdrant_endpoint_url = Field(default=None,
  validation_alias=AliasChoices("KATIB_QDRANT_ENDPOINT_URL", "QDRANT_ENDPOINT_URL"))`;
  `qdrant_api_key_name = Field(default="qdrant_api_key",
  validation_alias=AliasChoices("KATIB_QDRANT_API_KEY_NAME", "QDRANT_API_KEY_NAME"))`. The dev value is wrapped in quotes with a leading space
  (`= "https://..."`) *(verified)*, so **strip surrounding whitespace/quotes** in a
  field validator. Resolve secret files via the same `read_secret_file` helper
  `gemini_client.py` uses.
- `app_state.get_notes_deps()` **lazily** initializes on first call and caches a
  `NotesDeps` bundle: `QdrantClient`, sparse `SparseTextEmbedding("Qdrant/bm25")`,
  `surah_lengths`, **and one reusable Gemini client** — inject it into `NotesDeps`, do NOT
  rely on the `gemini_client.py` module global (readiness and transcription both need it,
  **Gemini-ownership finding**); dense `TextEmbedding(...e5-large)` loads **only if
  `use_dense_fallback`** (Finding #7).
- **Failure lifecycle (lifecycle finding):** wrap init in try/except → raise typed
  `NotesUnavailable`; a **failed init is NOT cached** (next request retries); partial
  resources are **closed/discarded** on failure; retries apply **only to transient**
  errors (network/timeout), not config/auth errors; and all clients (Qdrant, Gemini) are
  **closed on app shutdown** (lifespan teardown).
- **`main.py` lifespan does NOT hard-load these** — a Qdrant/model/config failure must
  never prevent app startup or `/api/analyse`. Optionally warm them in a background task.
- **Readiness/gating:** `/api/notes` (and `/api/notes/health`) return **503** with a
  clear message when ANY of: notes deps (Qdrant / sparse model) unavailable; **Gemini
  client or API key unavailable** — transcription needs it, else the request passes the
  gate then fails mid-SSE (Finding #4); `not notes_enabled`; or **calibration is
  incomplete for the active mode (Finding #1)** — require `anchor_cfg.hybrid_thresholds_
  calibrated` when `use_dense_fallback` is on, otherwise `anchor_cfg.sparse_thresholds_
  calibrated`. Health must probe **all three** subsystems (Qdrant, embedding model,
  Gemini).

### 8.2 Orchestrator (`pipeline/orchestrator.py`) — Finding #8
```
async def run_pipeline(audio_path, *, deps, emit) -> NotesDocument
  spans  = await transcribe_to_spans(audio_path, gemini, spans_prompt)        # async (stage 1)
  await emit("transcript", reconstruct_transcript(spans))                     # transcript BEFORE notes
  result = await asyncio.to_thread(anchor_lesson, spans, qdrant,              # sync -> thread (§8.2)
                                   dense_or_None, sparse, surah_lengths, anchor_cfg)
  notes  = await format_notes(result, gemini, notes_cfg)                      # async (stage 3)
```
`reconstruct_transcript(spans)` joins spans in order (marking recited vs commentary) so
the UI shows the transcript first. **`emit` is an async callback (`await emit(event_type,
payload)`)** that enqueues onto the SSE response's `asyncio.Queue` — always `await` it so a
coroutine is never silently discarded (emit-contract finding). Emit a status event per
stage.

**Do not block the event loop (Finding #8).** `anchor_lesson` runs FastEmbed + synchronous
Qdrant calls; run it **and** the lazy dep initialization via `asyncio.to_thread`. Guard
initialization with an `asyncio.Lock` (init exactly once across concurrent requests) and
retry once on a transient Qdrant/embedding failure before surfacing `NotesUnavailable`.

### 8.3 API (`routes.py`)
Add `POST /api/notes` (leave `/api/analyse` byte-for-byte unchanged). **Do not copy
`/api/analyse`'s temp-file code (Finding #10)** — `os.path.join(temp_dir, file.filename)`
trusts the client filename (path-traversal risk). Use a **generated** temp filename,
stream the upload to disk, and in `finally` delete the **local** temp file (the remote
Gemini file is owned by `transcribe_to_spans`, §7). Return 503 per §8.1 gating before
doing any work. Stream SSE
in order: `{"type":"status",...}` per stage → `{"type":"transcript","markdown":...}` →
`{"type":"notes","markdown":...}` → `{"type":"error",...}` on failure.

**Queue lifecycle (producer/consumer) — required, else the route buffers everything,
hangs on an empty queue, or leaks work after disconnect:**
- Wrap the pipeline in a **producer coroutine**. A bare `create_task(run_pipeline(...))`
  has nowhere to catch errors, emit the **final notes** event, or enqueue the sentinel;
  and `emit` takes two args so it cannot be `queue.put` directly:
  ```python
  SENTINEL = object()
  async def emit(kind, payload):                       # 2-arg callback the pipeline calls
      field = "text" if kind == "status" else "markdown"   # match frontend SSE schema
      await queue.put({"type": kind, field: payload})
  async def produce():
      try:
          notes = await run_pipeline(..., emit=emit)   # emits status + transcript events
          await emit("notes", notes.markdown)          # FINAL notes event (run_pipeline returns it)
      except Exception as exc:
          await queue.put({"type": "error", "message": str(exc)})  # exactly one error event
      finally:
          await queue.put(SENTINEL)                    # ALWAYS terminate the generator
  task = asyncio.create_task(produce())
  ```
- The `EventSourceResponse` generator **concurrently drains and encodes each app event as
  an SSE `data:` frame**. A yielded dict is interpreted as `ServerSentEvent(**item)`, so
  yielding `{"type":...,"markdown":...}` raises `TypeError` — wrap it under `data` exactly
  like the existing `/api/analyse` (`yield {"data": <json>}`). The SENTINEL stays internal
  and is **never yielded**:
  ```python
  while True:
      item = await queue.get()
      if item is SENTINEL:                                    # internal terminator only
          break
      yield {"data": json.dumps(item, ensure_ascii=False)}    # ensure_ascii=False → Arabic/Roman-Urdu intact
  ```
- On **client disconnect**, cancel the producer task and `await` it (swallow
  `CancelledError`) so pipeline work — and the remote Gemini upload — does not keep
  running.
- **Temp-file cleanup happens only after the producer terminates** (in the producer's
  `finally`, or after awaiting the task), never while it may still read the file.

### 8.4 Frontend (ChatWindow) — Finding #9
- New `uploadAndGenerateNotes(...)` with a **persistent receive buffer** and a robust SSE
  parser (**SSE-delimiter finding**): **normalize `\r\n` → `\n`** and split events on a
  blank line, supporting **both `\n\n` and `\r\n\r\n`**; use a streaming `TextDecoder`
  with `{stream:true}` and a **final flush**; **retain an incomplete trailing event** in
  the buffer until its delimiter arrives; parse only complete `data:` events. The current
  `chatClient.ts` splits each network chunk independently and can lose events split across
  chunks — do not copy it. Handle `status`/`transcript`/`notes`/`error`.
- Render transcript then notes via the existing `ReactMarkdown`; show per-stage status;
  review badges/notes are already in the markdown. Add a **Download .md** button. Keep
  the transcription view; add notes as a section/tab on the same screen.

---

## 9. Config (`NotesConfig`)
`editor_model="gemini-3.5-flash"`, `editor_temperature=0.0`, `align_accept=0.6`,
`align_margin=0.15`, `align_min_tokens=2` (Finding #1), `preserve_on_llm_error=True`,
`show_english_reference=False`, `low_confidence_banner=True`,
`max_commentary_chars_per_call`.

---

## 10. Tests (offline; LLM + Qdrant mocked)
- `test_alignment.py`: 2:41/42/43/44 exact slices at spans `[6,8) [11,13) [16,18)` etc.,
  verbatim-substring (char-offset) extraction; an off-by-one verse → `confidence="low"`
  → full-verse fallback (never a wrong slice); garbage fragment → low → fallback; **a
  repeated-phrase tie/near-tie → `confidence="low"` + full-verse fallback (NOT earliest
  start, Finding #3)**; single candidate window → `second = 0.0`; **Juz boundary tests
  (Finding #9)** on both sides of 2:141/2:142 and 2:252/2:253, plus a lesson range that
  crosses a boundary (per-section Juz); Juz lookup for known verse_keys.
- `test_formatting.py`: grouping merges multiple phrases of one ayah into one ascending
  `Ayat` section; **payload `roman_urdu` never appears**; ID reconstruction is verbatim;
  out-of-range IDs dropped; LLM-error → flat verbatim bullets; nested bullets render;
  `review_notes` + per-segment `review_note` rendered; `low`+null-range → failed path;
  assert Arabic is never in the LLM request payload.
- `test_spans_prompt_contract.py` (Findings #5, #8): assert `transcription_spans_prompt`
  is **registered in the manifest and its file exists**, and that its text **explicitly
  requires one `ayah_quote` per recited phrase** (assert the consecutive-phrase rule is
  present) — a canned schema test alone does not test the prompt. Also: a canned spans
  JSON with consecutive `ayah_quote` spans groups into multiple phrase blocks under one
  ayah, validating via `parse_spans`. (Segmentation quality on real audio is a separate
  eval.)
- `test_pipeline.py`: 3 stages mocked; emits `transcript` before `notes`; per-stage
  status; malformed spans → clean error; `/api/analyse` path untouched; 503 gating when
  uncalibrated/deps down.
- **Delivery tests (delivery finding):** an **ASGI route test** (httpx `ASGITransport`)
  asserting real SSE **event ordering** (status → transcript → notes) by **parsing the
  wire-format `data:` frames** (not internal dicts) and **pre-stream 503** when gated; a **frontend parser test** (extract the SSE parser into a pure
  function) feeding **CRLF delimiters and arbitrarily split chunks** (events split
  mid-line) and asserting no event loss — this requires **adding Vitest + a `"test"`
  script to `ChatWindow/package.json`**, which currently has neither *(verified)*; add
  both `npm run build` **and `npm test`** to acceptance verification.
- **Disconnect lifecycle test (disconnect finding):** simulate an SSE client disconnect
  mid-stream and assert the producer task is **cancelled**, local temp + remote Gemini
  files are cleaned up, the generator terminates, and **no duplicate `error` event** is
  emitted.
Run under existing pytest config (`asyncio_mode=auto`, `testpaths=["tests"]`).

---

## 11. Out of scope / deferred
- Fixing the `roman_urdu` data defect / re-ingestion (separate data task).
- PDF export (ship `.md` first). Auth / notes persistence.

---

## 12. Acceptance / verification
- `cd Katib && python -m pytest tests/ -v` — green offline. Frontend:
  `cd ChatWindow && npm test` and `cd ChatWindow && npm run build` — both green.
- The **notes editor** never receives the anchored `arabic_text`, `transliteration`, or
  payload translations; rendered scripture fields come exclusively from deterministic
  code, and **every Arabic character in the output originates unchanged from the anchored
  payload** (§2).
- Every rendered Roman-Urdu sentence is reconstructed **verbatim** from a transcript
  sentence (provenance by ID); payload `roman_urdu` never rendered.
- Notes: ascending `Ayat N` sections, phrase blocks, per-phrase clean Arabic slices (or
  full-verse fallback), page chrome omitted; transcript emitted before notes.
- Every `needs_review` / `review_note` / `review_notes` / `unanchored_quote` /
  `low`|`failed` is visibly surfaced.
- **`/api/analyse` and the existing transcription UI work unchanged**; app starts even if
  Qdrant/models/config are unavailable; `/api/notes` returns 503 until deps ready AND
  **thresholds for the active anchoring mode** are calibrated (hybrid when dense fallback
  is on, else sparse).
```
