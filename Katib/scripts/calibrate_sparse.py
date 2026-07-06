import json, os
from pathlib import Path
from qdrant_client import QdrantClient
from fastembed import SparseTextEmbedding

from katib.anchoring.config import AnchorConfig
from katib.anchoring.models import parse_spans
from katib.anchoring.anchor import locate_range
from katib.anchoring.retrieval import scoped_search, build_window_filter
from katib.anchoring.surah_lengths import get_surah_lengths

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

# Construct dummy spans from labels
SPANS = []
for text, true_key in LABELS.items():
    SPANS.append({"type": "ayah_quote", "text": text, "spoken_ayah_number": None})

def label_for(text):
    for key, val in LABELS.items():
        if key.lower() in text.lower():
            return val
    return "?"

def score(p): return float(getattr(p, "score", 0.0) or 0.0)
def vkey(p):  return (getattr(p, "payload", {}) or {}).get("verse_key")

# Qdrant client initialization
from common.config import read_secret_file
from katib.config import settings
qdrant_url = settings.qdrant_endpoint_url
qdrant_api_key = read_secret_file(settings.qdrant_api_key_name)

from fastembed import SparseTextEmbedding, TextEmbedding
client = QdrantClient(url=qdrant_url, api_key=qdrant_api_key)
sparse = SparseTextEmbedding("Qdrant/bm25")
dense = TextEmbedding("intfloat/multilingual-e5-large")
cfg = AnchorConfig()  # sparse thresholds 0.0

spans = parse_spans(SPANS)

# Hardcode the locate window for Surah 3, [147, 177] as defined in calibration
loc_surah_id = 3
loc_start = 147
loc_end = 177
print(f"LOCATE (Hardcoded): surah={loc_surah_id} window=[{loc_start},{loc_end}]")

flt = build_window_filter(loc_surah_id, loc_start, loc_end)

print(f"{'label':>6} {'true':>7} {'pred':>7} {'top':>8} {'2nd':>8} {'margin':>8}  correct  fragment")
rows = []
for s in spans:
    if s.type != "ayah_quote": continue
    cfg.use_dense_fallback = True
    pts = scoped_search(client, dense, sparse, s.text, flt, cfg)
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
