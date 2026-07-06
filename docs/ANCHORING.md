# Verse Anchoring

The anchoring package is a deterministic stage between tagged transcription and
note formatting. It performs sparse retrieval over Quran transliteration,
confirms candidates with containment and sequence rules, and surfaces uncertain
matches for review. It makes no LLM or generative-model calls.

## Deliberate Design Decisions

- Retrieval is sparse-first instead of hybrid by default. The dense vector is
  meaning-based and includes an unreliable Roman Urdu source field.
- Unrecited verses fetched for strengthening are returned in `context_ayahs`.
  They are never inserted into the spoken `segments` list.
- `roman_urdu` is passed through as untrusted source data. It must not be
  presented as authoritative until the dataset is corrected and re-ingested.

## Sparse Calibration

Qdrant BM25 scores are collection-dependent and are not normalized.
`sparse_accept=0.0` and `sparse_margin=0.0` mean uncalibrated. With those
defaults, sparse retrieval can provide `possible_verse_key`, but cannot create a
trusted verse segment.

Before production wiring, run representative transcripts, record top scores and
top-one/top-two margins for known correct and incorrect matches, then configure
positive thresholds in the gap. Keep the fail-closed behavior when no clean gap
exists.

## Notes Pipeline

The notes route uses the separate `transcription_spans_prompt` prompt ID. It
buffers Gemini structured output, validates it with `parse_spans`, and requires
one `ayah_quote` per naturally recited phrase. The original
`transcription_prompt` remains on v1, so `/api/analyse` keeps its existing
streaming-text behavior.

The formatter never renders payload `roman_urdu`. It reconstructs the teacher's
Roman-Urdu commentary from transcript sentence IDs and injects Quran Arabic and
transliteration only from anchored payload fields. Any low-confidence or
unanchored reference remains visible in the markdown.

## Runtime Wiring

The notes dependencies are lazy and cached. The first enabled `/api/notes`
request initializes Qdrant, `SparseTextEmbedding("Qdrant/bm25")`, the optional
dense E5 model, and a reusable Gemini client. Initialization failures do not
prevent app startup or `/api/analyse`, and failed initialization is not cached.

`/api/notes` remains gated until thresholds for the active anchoring mode are
positive and calibrated. `/api/notes/health` reports readiness. All clients are
closed during application shutdown.

The universal Query API requires `qdrant-client>=1.10.0` and Qdrant server 1.10
or newer.
