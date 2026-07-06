"""Lazy, non-fatal dependencies for the notes pipeline."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from common.config import read_secret_file
from google import genai

from katib.anchoring import AnchorConfig, get_surah_lengths
from katib.config import settings
from katib.formatting import NotesConfig


class NotesUnavailable(RuntimeError):
    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


@dataclass
class NotesDeps:
    qdrant: Any
    sparse: Any
    dense: Any | None
    surah_lengths: dict[int, int]
    gemini: Any
    anchor_config: AnchorConfig
    notes_config: NotesConfig


_notes_deps: NotesDeps | None = None
_init_lock = asyncio.Lock()
_REQUIRED_INTEGER_PAYLOAD_INDEXES = ("surah_id", "ayah_id")


def build_anchor_config() -> AnchorConfig:
    return AnchorConfig(
        collection_name=settings.qdrant_collection,
        sparse_accept=settings.anchor_sparse_accept,
        sparse_margin=settings.anchor_sparse_margin,
        hybrid_accept=settings.anchor_hybrid_accept,
        hybrid_margin=settings.anchor_hybrid_margin,
        use_dense_fallback=settings.anchor_use_dense_fallback,
    )


def _validate_gate(anchor_config: AnchorConfig) -> None:
    if not settings.notes_enabled:
        raise NotesUnavailable("notes generation is disabled")
    if anchor_config.use_dense_fallback:
        calibrated = anchor_config.hybrid_thresholds_calibrated
        mode = "hybrid"
    else:
        calibrated = anchor_config.sparse_thresholds_calibrated
        mode = "sparse"
    if not calibrated and not settings.notes_allow_uncalibrated:
        raise NotesUnavailable(f"{mode} anchoring thresholds are not calibrated")
    if not settings.qdrant_endpoint_url:
        raise NotesUnavailable("Qdrant endpoint is not configured")


def _validate_collection_schema(collection: Any) -> None:
    payload_schema = collection.payload_schema or {}
    missing: list[str] = []
    for field_name in _REQUIRED_INTEGER_PAYLOAD_INDEXES:
        index_info = payload_schema.get(field_name)
        data_type = getattr(index_info, "data_type", index_info)
        type_value = getattr(data_type, "value", data_type)
        if type_value != "integer":
            missing.append(field_name)
    if missing:
        fields = ", ".join(missing)
        raise NotesUnavailable(
            f'Qdrant collection "{settings.qdrant_collection}" is missing required '
            f"integer payload indexes: {fields}. Run qdrant_ingest.py "
            "--ensure-indexes-only."
        )


def _initialize_vector_deps(anchor_config: AnchorConfig) -> tuple[Any, Any, Any | None]:
    from fastembed import SparseTextEmbedding, TextEmbedding
    from qdrant_client import QdrantClient

    api_key = read_secret_file(settings.qdrant_api_key_name or "")
    qdrant = QdrantClient(url=settings.qdrant_endpoint_url, api_key=api_key)
    try:
        _validate_collection_schema(qdrant.get_collection(settings.qdrant_collection))
        sparse = SparseTextEmbedding("Qdrant/bm25")
        dense = (
            TextEmbedding("intfloat/multilingual-e5-large")
            if anchor_config.use_dense_fallback
            else None
        )
        _probe_vector_deps(qdrant, sparse, dense)
        return qdrant, sparse, dense
    except Exception:
        qdrant.close()
        raise


def _probe_vector_deps(qdrant: Any, sparse: Any, dense: Any | None) -> None:
    _validate_collection_schema(qdrant.get_collection(settings.qdrant_collection))
    next(iter(sparse.embed(["katib readiness probe"])))
    if dense is not None:
        next(iter(dense.embed(["query: katib readiness probe"])))


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, (ConnectionError, TimeoutError, OSError)):
        return True
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    return isinstance(status_code, int) and status_code >= 500


async def _close_clients(qdrant: Any | None, gemini: Any | None) -> None:
    if qdrant is not None:
        await asyncio.to_thread(qdrant.close)
    if gemini is not None:
        await asyncio.to_thread(gemini.close)


async def _initialize_notes_deps(anchor_config: AnchorConfig) -> NotesDeps:
    qdrant = None
    gemini = None
    try:
        qdrant, sparse, dense = await asyncio.to_thread(
            _initialize_vector_deps,
            anchor_config,
        )
        api_key = read_secret_file(settings.gemini_api_key_name)
        if not api_key:
            raise NotesUnavailable("Gemini API key is unavailable")
        gemini = genai.Client(api_key=api_key)
        notes_config = NotesConfig()
        await gemini.aio.models.get(model=notes_config.editor_model)
        return NotesDeps(
            qdrant=qdrant,
            sparse=sparse,
            dense=dense,
            surah_lengths=get_surah_lengths(),
            gemini=gemini,
            anchor_config=anchor_config,
            notes_config=notes_config,
        )
    except Exception:
        await _close_clients(qdrant, gemini)
        raise


async def _probe_cached_deps(deps: NotesDeps) -> None:
    try:
        await asyncio.to_thread(
            _probe_vector_deps,
            deps.qdrant,
            deps.sparse,
            deps.dense,
        )
        await deps.gemini.aio.models.get(model=deps.notes_config.editor_model)
    except Exception as exc:
        raise NotesUnavailable(
            f"notes dependencies failed readiness checks: {exc}",
            transient=_is_transient(exc),
        ) from exc


async def get_notes_deps() -> NotesDeps:
    """Return cached dependencies, initializing once without poisoning failures."""

    global _notes_deps
    anchor_config = build_anchor_config()
    _validate_gate(anchor_config)
    if _notes_deps is not None:
        await _probe_cached_deps(_notes_deps)
        return _notes_deps

    async with _init_lock:
        if _notes_deps is not None:
            await _probe_cached_deps(_notes_deps)
            return _notes_deps
        for attempt in range(2):
            try:
                _notes_deps = await _initialize_notes_deps(anchor_config)
                return _notes_deps
            except NotesUnavailable:
                raise
            except Exception as exc:
                transient = _is_transient(exc)
                if not transient or attempt == 1:
                    raise NotesUnavailable(
                        f"notes dependencies are unavailable: {exc}",
                        transient=transient,
                    ) from exc
                await asyncio.sleep(0.25)
    raise NotesUnavailable("notes dependencies are unavailable")


async def close_notes_deps() -> None:
    global _notes_deps
    deps, _notes_deps = _notes_deps, None
    if deps is not None:
        await _close_clients(deps.qdrant, deps.gemini)


def reset_notes_deps_for_tests() -> None:
    global _notes_deps
    _notes_deps = None
