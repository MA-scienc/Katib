"""Qdrant retrieval and deterministic transliteration comparison."""

from __future__ import annotations

from typing import Any, Iterable

from qdrant_client.models import (
    FieldCondition,
    Filter,
    Fusion,
    FusionQuery,
    MatchValue,
    Prefetch,
    Range,
    SparseVector,
)

from katib.anchoring.config import AnchorConfig
from katib.anchoring.models import ContextAyah
from katib.anchoring.normalize import normalize


def _as_list(value: Any) -> list[Any]:
    return value.tolist() if hasattr(value, "tolist") else list(value)


def _first_embedding(model: Any, texts: list[str]) -> Any:
    return next(iter(model.embed(texts)))


def embed_query(
    dense_model: Any | None,
    sparse_model: Any,
    fragment: str,
    *,
    include_dense: bool = True,
) -> tuple[list[float] | None, list[int], list[float]]:
    """Embed a fragment, avoiding dense inference when it is disabled."""

    sparse = _first_embedding(sparse_model, [fragment])
    dense: list[float] | None = None
    if include_dense:
        if dense_model is None:
            raise ValueError("dense_model is required when dense fallback is enabled")
        dense = _as_list(_first_embedding(dense_model, [f"query: {fragment}"]))
    return dense, _as_list(sparse.indices), _as_list(sparse.values)


def build_window_filter(surah_id: int, start: int, end: int) -> Filter:
    """Restrict a query to one inclusive Quran range."""

    return Filter(
        must=[
            FieldCondition(key="surah_id", match=MatchValue(value=surah_id)),
            FieldCondition(key="ayah_id", range=Range(gte=start, lte=end)),
        ]
    )


def scoped_search(
    client: Any,
    dense_model: Any | None,
    sparse_model: Any,
    fragment: str,
    flt: Filter | None,
    config: AnchorConfig,
) -> list[Any]:
    """Search transliteration vectors, optionally adding meaning-vector RRF."""

    dense, indices, values = embed_query(
        dense_model,
        sparse_model,
        fragment,
        include_dense=config.use_dense_fallback,
    )
    sparse_query = SparseVector(indices=indices, values=values)

    if not config.use_dense_fallback:
        response = client.query_points(
            collection_name=config.collection_name,
            query=sparse_query,
            using=config.sparse_vector_name,
            query_filter=flt,
            with_payload=True,
            limit=config.query_limit,
        )
        return list(response.points)

    response = client.query_points(
        collection_name=config.collection_name,
        prefetch=[
            Prefetch(
                query=sparse_query,
                using=config.sparse_vector_name,
                filter=flt,
                limit=config.prefetch_limit,
            ),
            Prefetch(
                query=dense,
                using=config.dense_vector_name,
                filter=flt,
                limit=config.prefetch_limit,
            ),
        ],
        query=FusionQuery(fusion=Fusion.RRF),
        query_filter=flt,
        with_payload=True,
        limit=config.query_limit,
    )
    return list(response.points)


def _scroll_range(
    client: Any,
    surah_id: int,
    start: int,
    end: int,
    config: AnchorConfig,
) -> list[Any]:
    records: list[Any] = []
    offset: Any | None = None
    flt = build_window_filter(surah_id, start, end)

    while True:
        page, next_offset = client.scroll(
            collection_name=config.collection_name,
            scroll_filter=flt,
            limit=config.scroll_page,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        records.extend(page)
        if next_offset is None:
            break
        offset = next_offset

    return sorted(records, key=lambda record: int(record.payload["ayah_id"]))


def fetch_window_verses(
    client: Any,
    surah_id: int,
    start: int,
    end: int,
    config: AnchorConfig,
) -> list[Any]:
    return _scroll_range(client, surah_id, start, end, config)


def fetch_range_context(
    client: Any,
    surah_id: int,
    start: int,
    end: int,
    exclude_keys: Iterable[str],
    config: AnchorConfig,
) -> list[ContextAyah]:
    """Return unrecited verses separately from spoken segments."""

    excluded = set(exclude_keys)
    context: list[ContextAyah] = []
    for record in _scroll_range(client, surah_id, start, end, config):
        payload = record.payload
        if payload["verse_key"] in excluded:
            continue
        context.append(
            ContextAyah(
                verse_key=payload["verse_key"],
                surah_name=payload["surah_name"],
                arabic_text=payload.get("arabic_text"),
                transliteration=payload.get("transliteration"),
                english_translation=payload.get("english_translation"),
                roman_urdu=payload.get("roman_urdu"),
            )
        )
    return context


def fragment_contain_score(fragment: str, transliteration: str) -> float:
    """Score spacing-insensitive character containment in the range 0..1."""

    needle = normalize(fragment).replace(" ", "")
    haystack = normalize(transliteration).replace(" ", "")
    if not needle or not haystack:
        return 0.0
    if needle in haystack:
        return 1.0
    if len(needle) < 3 or len(haystack) < 3:
        return 0.0

    needle_grams = {needle[index : index + 3] for index in range(len(needle) - 2)}
    haystack_grams = {haystack[index : index + 3] for index in range(len(haystack) - 2)}
    denominator = min(len(needle_grams), len(haystack_grams))
    if denominator == 0:
        return 0.0
    return len(needle_grams & haystack_grams) / denominator
