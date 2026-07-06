from __future__ import annotations

from types import SimpleNamespace

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    Modifier,
    PointStruct,
    SparseVector,
    SparseVectorParams,
    VectorParams,
)

from katib.anchoring.config import AnchorConfig
from katib.anchoring.retrieval import (
    build_window_filter,
    fetch_range_context,
    fetch_window_verses,
    scoped_search,
)


class FakeSparseModel:
    def embed(self, texts: list[str]):
        for text in texts:
            ayah = int(text.removeprefix("verse "))
            yield SimpleNamespace(indices=[ayah], values=[1.0])


class FakeDenseModel:
    def embed(self, texts: list[str]):
        for text in texts:
            ayah = int(text.removeprefix("query: verse "))
            yield [1.0, float(ayah % 2)]


def payload(ayah: int) -> dict[str, object]:
    return {
        "verse_key": f"2:{ayah}",
        "surah_id": 2,
        "ayah_id": ayah,
        "surah_name": "Al-Baqarah",
        "arabic_text": f"arabic {ayah}",
        "transliteration": f"verse {ayah}",
        "english_translation": f"English {ayah}",
        "roman_urdu": f"Roman {ayah}",
    }


def build_client() -> QdrantClient:
    client = QdrantClient(":memory:")
    client.create_collection(
        collection_name="quran_hybrid",
        vectors_config={"meaning_dense": VectorParams(size=2, distance=Distance.COSINE)},
        sparse_vectors_config={"phonetic_sparse": SparseVectorParams(modifier=Modifier.IDF)},
    )
    client.upsert(
        collection_name="quran_hybrid",
        points=[
            PointStruct(
                id=20000 + ayah,
                vector={
                    "meaning_dense": [1.0, float(ayah % 2)],
                    "phonetic_sparse": SparseVector(indices=[ayah], values=[1.0]),
                },
                payload=payload(ayah),
            )
            for ayah in range(40, 51)
        ],
    )
    return client


def test_sparse_query_and_window_filter_use_real_qdrant_models() -> None:
    client = build_client()
    config = AnchorConfig(query_limit=5, fetch_full_range=False)
    points = scoped_search(
        client,
        dense_model=FakeDenseModel(),
        sparse_model=FakeSparseModel(),
        fragment="verse 45",
        flt=build_window_filter(2, 43, 47),
        config=config,
    )

    assert points[0].payload["verse_key"] == "2:45"
    assert all(43 <= point.payload["ayah_id"] <= 47 for point in points)


def test_scroll_paginates_sorts_and_keeps_context_separate() -> None:
    client = build_client()
    config = AnchorConfig(scroll_page=3)

    records = fetch_window_verses(client, 2, 40, 50, config)
    context = fetch_range_context(client, 2, 43, 47, {"2:45"}, config)

    assert [record.payload["ayah_id"] for record in records] == list(range(40, 51))
    assert [ayah.verse_key for ayah in context] == ["2:43", "2:44", "2:46", "2:47"]
    assert all(ayah.type == "context_verse" for ayah in context)


def test_dense_model_is_not_called_in_sparse_only_mode() -> None:
    class ExplodingDenseModel:
        def embed(self, _texts: list[str]):
            raise AssertionError("dense inference must stay disabled")

    client = build_client()
    points = scoped_search(
        client,
        dense_model=ExplodingDenseModel(),
        sparse_model=FakeSparseModel(),
        fragment="verse 46",
        flt=None,
        config=AnchorConfig(),
    )

    assert points[0].payload["verse_key"] == "2:46"


def test_opt_in_hybrid_query_uses_real_prefetch_and_fusion() -> None:
    client = build_client()
    points = scoped_search(
        client,
        dense_model=FakeDenseModel(),
        sparse_model=FakeSparseModel(),
        fragment="verse 45",
        flt=build_window_filter(2, 43, 47),
        config=AnchorConfig(use_dense_fallback=True),
    )

    assert points
    assert all(43 <= point.payload["ayah_id"] <= 47 for point in points)
