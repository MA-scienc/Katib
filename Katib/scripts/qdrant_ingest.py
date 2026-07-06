import argparse
import json
import os
from itertools import islice
from pathlib import Path

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    Modifier,
    PayloadSchemaType,
    PointStruct,
    Prefetch,
    SparseVector,
    SparseVectorParams,
    VectorParams,
)

# -----------------------------------------------------------------------------
# DENSE EMBEDDING CONTRACT:
# For query time retrieval in FastAPI, use exactly this format for the query:
# query_string = f"query: {roman_urdu_query}".strip()
# (Or if english is provided: f"query: {roman_urdu_query} \n {english_query}".strip())
# You MUST use the 'query: ' prefix because we are using the E5 model.
# -----------------------------------------------------------------------------

# Setup Paths relative to Katib/scripts
PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_FILE = PROJECT_ROOT / "LocalDev" / "storage" / "quran_rag.jsonl"
ENV_FILE = PROJECT_ROOT / "LocalDev" / "local-dev.env"
SECRET_FILE = PROJECT_ROOT / "LocalDev" / "secrets" / "qdrant_api_key"

def load_env():
    """Load non-secret variables from .env and secret API key from secrets folder."""
    print(f"Loading env from {ENV_FILE}")
    if ENV_FILE.exists():
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    os.environ[key.strip()] = val.strip(' "\'')
    else:
        print("Warning: ENV_FILE does not exist.")

    print(f"Loading secret from {SECRET_FILE}")
    if SECRET_FILE.exists():
        with open(SECRET_FILE, "r", encoding="utf-8") as f:
            os.environ["QDRANT_API_KEY"] = f.read().strip()
    else:
        print("Warning: SECRET_FILE does not exist.")

def batched(iterable, n):
    """Batch data into tuples of length n using lazy generation."""
    it = iter(iterable)
    while batch := tuple(islice(it, n)):
        yield batch


def ensure_payload_indexes(client, collection_name):
    """Create the integer indexes required by anchoring window filters."""

    for field_name in ("surah_id", "ayah_id"):
        print(f"Ensuring integer payload index '{field_name}'...")
        client.create_payload_index(
            collection_name=collection_name,
            field_name=field_name,
            field_schema=PayloadSchemaType.INTEGER,
            wait=True,
        )


def search_test(client, dense_model, sparse_model, collection_name, query_text):
    """Run a quick hybrid search test to validate the pipeline."""
    print(f"\n--- Running Hybrid Test Query: '{query_text}' ---")

    # 1. Embed query
    # E5 requires the 'query: ' prefix for the dense model
    dense_vec = list(dense_model.embed([f"query: {query_text}"]))[0].tolist()
    sparse_vec_obj = list(sparse_model.embed([query_text]))[0]

    from qdrant_client.models import Fusion, FusionQuery
    # 2. Query Qdrant with Reciprocal Rank Fusion (RRF) Hybrid Search
    results = client.query_points(
        collection_name=collection_name,
        prefetch=[
            Prefetch(
                query=dense_vec,
                using="meaning_dense",
                limit=5,
            ),
            Prefetch(
                query=SparseVector(
                    indices=sparse_vec_obj.indices.tolist(),
                    values=sparse_vec_obj.values.tolist(),
                ),
                using="phonetic_sparse",
                limit=5,
            )
        ],
        query=FusionQuery(fusion=Fusion.RRF), # Triggers RRF fusion across prefetches
        limit=5,
        with_payload=True
    )

    for i, p in enumerate(results.points):
        print(f"\nResult #{i+1} (Score: {p.score:.3f}):")
        print(f"Surah {p.payload.get('surah_name')} ({p.payload.get('verse_key')})")
        print(f"Roman Urdu: {p.payload.get('roman_urdu')}")
        print(f"Arabic: {p.payload.get('arabic_text')}")
    print("---------------------------------------------------\n")

def main():
    parser = argparse.ArgumentParser(description="Qdrant Hybrid Ingestion Script")
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Drop and recreate the Qdrant collection",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Limit ingestion to N verses for smoke testing",
        default=None,
    )
    parser.add_argument("--skip", type=int, help="Skip first N verses (for resuming)", default=None)
    parser.add_argument(
        "--test-query",
        type=str,
        help="Run a test query after ingestion to verify",
        default=None,
    )
    parser.add_argument(
        "--ensure-indexes-only",
        action="store_true",
        help="Create required payload indexes without embedding or ingesting data",
    )
    args = parser.parse_args()

    load_env()

    qdrant_url = os.environ.get("QDRANT_ENDPOINT_URL")
    qdrant_api_key = os.environ.get("QDRANT_API_KEY")

    if not qdrant_url or not qdrant_api_key:
        print("Error: Qdrant URL or API Key not found in environment.")
        print(f"URL: {qdrant_url}")
        print(f"API Key: {qdrant_api_key}")
        return

    print("Initializing Qdrant Client...")
    client = QdrantClient(
        url=qdrant_url,
        api_key=qdrant_api_key
    )

    collection_name = "quran_hybrid"

    if args.recreate and client.collection_exists(collection_name):
        print(f"Dropping existing collection '{collection_name}' (--recreate flag used)...")
        client.delete_collection(collection_name)

    # 1. Create Collection with Both Vectors
    if not client.collection_exists(collection_name):
        print(f"Creating collection '{collection_name}'...")
        client.create_collection(
            collection_name=collection_name,
            vectors_config={
                # BGE-M3 outputs 1024-dimensional vectors.
                "meaning_dense": VectorParams(size=1024, distance=Distance.COSINE)
            },
            sparse_vectors_config={
                "phonetic_sparse": SparseVectorParams(modifier=Modifier.IDF)
            },
        )
    else:
        print(f"Collection '{collection_name}' already exists. Idempotently overwriting points.")

    ensure_payload_indexes(client, collection_name)
    if args.ensure_indexes_only:
        print("Required payload indexes are ready.")
        client.close()
        return

    print("Loading embedding models (this may take a minute to download weights the first time)...")
    dense_model = TextEmbedding("intfloat/multilingual-e5-large")
    sparse_model = SparseTextEmbedding("Qdrant/bm25")

    print("Preparing data stream...")
    def record_generator():
        count = 0
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            for i, line in enumerate(f):
                if args.skip and i < args.skip:
                    continue
                if args.limit and count >= args.limit:
                    break
                try:
                    yield json.loads(line)
                    count += 1
                except json.JSONDecodeError as e:
                    print(f"Warning: Skipping malformed JSON line. Error: {e}")

    batch_size = 100
    total_upserted = 0

    # 2. Iterate lazily using generators to prevent OOM
    for batch_records in batched(record_generator(), batch_size):
        dense_docs = []
        sparse_docs = []
        valid_records = []
        points = []

        # Parse text ensuring no literal "None" and safely skip malformed rows
        for r in batch_records:
            try:
                roman_urdu = (r.get("romanUrduTranslation") or "").strip()
                english = (r.get("englishTranslation") or "").strip()
                translit = (r.get("transliteration") or "").strip()

                dense_docs.append(f"passage: {roman_urdu} \n {english}".strip())
                sparse_docs.append(translit)
                valid_records.append(r)
            except Exception as e:
                verse_key = r.get("id", "Unknown")
                print(f"Warning: Skipping malformed verse {verse_key} during parsing. Error: {e}")

        if not valid_records:
            continue

        # 3. Generate embeddings lazily for the batch
        dense_embeddings = list(dense_model.embed(dense_docs))
        sparse_embeddings = list(sparse_model.embed(sparse_docs))

        # 4. Construct PointStructs
        for i, r in enumerate(valid_records):
            try:
                # Deterministic Point ID: 114 * 10000 + 6 = 1140006
                point_id = r.get("surah", 0) * 10000 + r.get("ayah", 0)

                # CRITICAL FIX: Explicitly wrap in Qdrant's SparseVector model
                s_emb = sparse_embeddings[i]
                sparse_vector_obj = SparseVector(
                    indices=s_emb.indices.tolist(),
                    values=s_emb.values.tolist()
                )

                payload = {
                    "verse_key": r.get("id"),
                    "surah_id": r.get("surah"),
                    "ayah_id": r.get("ayah"),
                    "surah_name": r.get("surah_name"),
                    "arabic_text": r.get("text"),
                    "urdu_nastaliq": r.get("urduTranslation"),
                    "roman_urdu": r.get("romanUrduTranslation"),
                    "english_translation": r.get("englishTranslation"),
                    "transliteration": r.get("transliteration")
                }

                points.append(PointStruct(
                    id=point_id,
                    vector={
                        "meaning_dense": dense_embeddings[i].tolist(),
                        "phonetic_sparse": sparse_vector_obj
                    },
                    payload=payload
                ))
            except Exception as e:
                verse_key = r.get("id", "Unknown")
                print(f"Warning: Failed to construct point for {verse_key}. Error: {e}")

        if points:
            # 5. Upsert batch
            client.upsert(
                collection_name=collection_name,
                points=points
            )
        total_upserted += len(points)
        print(f"Upserted {total_upserted} verses...")

    print("Hybrid Vector Ingestion Complete!")

    if args.test_query:
        search_test(client, dense_model, sparse_model, collection_name, args.test_query)

if __name__ == "__main__":
    main()
