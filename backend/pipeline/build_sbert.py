"""Stretch goal: encode every indexed product with Sentence-BERT (all-MiniLM-L6-v2, 384 dims).

Writes sbert_vecs.npy (row-aligned with products.parquet) and sbert.json into the index folder.
Needs backend/requirements-sbert.txt. On a laptop CPU this takes roughly 10–20 minutes.

    python -m pipeline.build_sbert
"""
import argparse
import json
import time

import numpy as np
import pandas as pd

from app.config import get_settings
from app.services.sbert import MODEL_NAME, product_text


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reviews", type=int, default=3, help="most helpful reviews included per product")
    ap.add_argument("--batch", type=int, default=128)
    args = ap.parse_args()
    from sentence_transformers import SentenceTransformer

    s = get_settings()
    t0 = time.time()
    products = pd.read_parquet(s.index_dir / "products.parquet", columns=["parent_asin", "category", "title"])
    texts = {}
    for cat in products["category"].unique():
        rev = pd.read_parquet(s.interim_dir / f"{cat}_reviews.parquet", columns=["parent_asin", "text"])
        top = rev.groupby("parent_asin", sort=False)["text"].apply(lambda x: list(x.head(args.reviews)))
        for a, t in zip(products.loc[products.category == cat, "parent_asin"], products.loc[products.category == cat, "title"]):
            texts[a] = product_text(t, top.get(a, []))
    docs = [texts[a] for a in products["parent_asin"]]
    print(f"encoding {len(docs):,} products with {MODEL_NAME} …", flush=True)
    model = SentenceTransformer(MODEL_NAME, device="cpu")
    vecs = model.encode(docs, batch_size=args.batch, normalize_embeddings=True, convert_to_numpy=True,
                        show_progress_bar=True).astype(np.float32)
    np.save(s.index_dir / "sbert_vecs.npy", vecs)
    meta = {"model": MODEL_NAME, "dims": int(vecs.shape[1]), "products": len(docs),
            "text": f"title | top {args.reviews} most helpful reviews, max 900 characters",
            "seconds": round(time.time() - t0, 1)}
    (s.index_dir / "sbert.json").write_text(json.dumps(meta, indent=2))
    print(meta)


if __name__ == "__main__":
    main()
