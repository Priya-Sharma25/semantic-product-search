"""Step 5: build the search index from a trained model.

Writes a self-contained folder artifacts/index/<name>/:
  product_vecs.npy   SIF product vectors, unit length (one row per product)
  pc.npy             common component removed from every vector (also removed from queries)
  products.parquet   product metadata, row-aligned with product_vecs.npy
  bm25.npz, bm25_vocab.json   keyword baseline
  reviews.sqlite     reviews and snippet sentences for display
  vectors.kv, phrases.pkl, meta.json

    python -m pipeline.build_index --model default
"""
import argparse
import json
import os
import shutil
import sqlite3
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from gensim.models import KeyedVectors
from gensim.models.phrases import FrozenPhrases
from scipy import sparse

from app.config import CATEGORIES, get_settings
from app.core.bm25 import bm25_matrix
from app.core.text import split_sentences, tokenize
from app.core.vectors import first_component, normalize, remove_component, sif_weights

_W: dict = {}


def _init_worker(model_dir: str, sif_a: float, part_weights: tuple[float, float, float] = (2, 1, 1)) -> None:
    kv = KeyedVectors.load(str(Path(model_dir) / "vectors.kv"), mmap="r")
    _W["kv"] = kv
    _W["phraser"] = FrozenPhrases.load(str(Path(model_dir) / "phrases.pkl"))
    _W["weights"] = sif_weights(kv, sif_a)
    _W["parts"] = np.asarray(part_weights, dtype=np.float32)


def _part_sum(text: str):
    """SIF-weighted sum of the known word vectors in one text part, and how many were known."""
    kv, w = _W["kv"], _W["weights"]
    idx = [kv.key_to_index[t] for t in _W["phraser"][tokenize(text)] if t in kv.key_to_index]
    if not idx:
        return np.zeros(kv.vector_size, np.float32), 0
    return (kv.vectors[idx] * w[idx, None]).sum(0), len(idx)


def _embed_doc(doc: tuple[str, str, str, str]):
    """Product vector = sum_c w_c * S_c / sum_c w_c * n_c over parts c = (title, features+description, reviews).

    With weights (2, 1, 1) this equals the SIF mean over 'title twice + features + description + reviews';
    the tuned setting (8, 0, 0.25) leans on the title and uses reviews lightly (see pipeline/tune.py)."""
    title, meta, reviews, bm25_text = doc
    sums, counts = zip(*(_part_sum(t) for t in (title, meta, reviews)))
    w = _W["parts"]
    den = float((w * np.asarray(counts)).sum())
    if den == 0:   # e.g. only features are known but their weight is 0: fall back to an even mix
        w, den = np.ones(3, np.float32), float(sum(counts))
    vec = None if den == 0 else (sum(wc * sc for wc, sc in zip(w, sums)) / den).astype(np.float32)
    return vec, dict(Counter(tokenize(bm25_text)))


def _doc(prod, reviews: pd.DataFrame, bm25_title_repeat: int) -> tuple[str, str, str, str]:
    review_text = " \n ".join(t for t in reviews["text"].tolist() if t)
    meta = " \n ".join(p for p in (prod["features"], prod["description"]) if p)
    # BM25 keeps its original document (title twice + features + description + reviews) so the baseline is unchanged.
    bm25 = " \n ".join(p for p in [prod["title"]] * bm25_title_repeat + [meta, review_text] if p)
    return prod["title"] or "", meta, review_text, bm25


def build_index(interim_dir: Path, categories: list[str], model_dir: Path, out_dir: Path, *,
                part_weights: tuple[float, float, float] = (2, 1, 1), bm25_title_repeat: int = 2,
                sif_a: float = 1e-3, max_sentences: int = 12,
                display_reviews: int = 8, bm25_min_df: int = 2, workers: int = 1,
                max_products_per_category: int | None = None, max_reviews_per_product: int | None = None) -> dict:
    t0 = time.time()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    db = sqlite3.connect(out_dir / "reviews.sqlite")
    db.executescript("""
        CREATE TABLE reviews (product_row INTEGER, rating REAL, title TEXT, text TEXT, helpful_vote INTEGER, verified INTEGER);
        CREATE TABLE sentences (product_row INTEGER, text TEXT);
    """)

    pool = Pool(workers, _init_worker, (str(model_dir), sif_a, tuple(part_weights))) if workers > 1 else None
    if pool is None:
        _init_worker(str(model_dir), sif_a, tuple(part_weights))

    vectors, meta_rows = [], []
    vocab: dict[str, int] = {}
    indptr, indices, tfs = [0], [], []
    skipped = 0
    for cat in categories:
        products = pd.read_parquet(interim_dir / f"{cat}_products.parquet")
        if max_products_per_category:
            products = products.nlargest(max_products_per_category, "n_reviews")
        reviews = pd.read_parquet(interim_dir / f"{cat}_reviews.parquet")
        reviews = reviews[reviews["parent_asin"].isin(set(products["parent_asin"]))]
        groups = {a: (g.head(max_reviews_per_product) if max_reviews_per_product else g)   # most helpful first
                  for a, g in reviews.groupby("parent_asin", sort=False)}
        prods = [p for p in products.to_dict("records") if p["parent_asin"] in groups]
        print(f"[{cat}] embedding {len(prods):,} products …", flush=True)
        texts = [_doc(p, groups[p["parent_asin"]], bm25_title_repeat) for p in prods]
        results = pool.imap(_embed_doc, texts, chunksize=64) if pool else map(_embed_doc, texts)

        review_rows, sentence_rows = [], []
        for prod, (vec, counts) in zip(prods, results):
            if vec is None:
                skipped += 1
                continue
            row = len(vectors)
            vectors.append(vec)
            meta_rows.append({k: prod.get(k) for k in ("parent_asin", "category", "title", "store", "price",
                                                       "average_rating", "rating_number", "n_reviews",
                                                       "image_url", "categories")}
                             | {"features": (prod.get("features") or "")[:600],
                                "description": (prod.get("description") or "")[:600]})
            for term, n in counts.items():
                tid = vocab.setdefault(term, len(vocab))
                indices.append(tid)
                tfs.append(n)
            indptr.append(len(indices))
            g = groups[prod["parent_asin"]]
            for r in g.head(display_reviews).itertuples(index=False):
                review_rows.append((row, r.rating, r.title, r.text, int(r.helpful_vote), int(r.verified_purchase)))
            n_sent = 0
            for text in g["text"]:
                for s in split_sentences(text):
                    sentence_rows.append((row, s))
                    n_sent += 1
                    if n_sent >= max_sentences:
                        break
                if n_sent >= max_sentences:
                    break
        db.executemany("INSERT INTO reviews VALUES (?,?,?,?,?,?)", review_rows)
        db.executemany("INSERT INTO sentences VALUES (?,?)", sentence_rows)
        db.commit()
    if pool:
        pool.close()
        pool.join()

    db.executescript("CREATE INDEX ix_reviews ON reviews(product_row); CREATE INDEX ix_sent ON sentences(product_row);")
    db.close()
    if not vectors:
        raise RuntimeError("No product could be embedded; check that the model vocabulary matches the data.")

    print("finishing product vectors (SIF common-component removal) …", flush=True)
    matrix = np.vstack(vectors).astype(np.float32)
    pc = first_component(matrix)
    matrix = normalize(remove_component(matrix, pc)).astype(np.float32)
    np.save(out_dir / "product_vecs.npy", matrix)
    np.save(out_dir / "pc.npy", pc)
    pd.DataFrame(meta_rows).to_parquet(out_dir / "products.parquet", index=False)

    print("building BM25 baseline …", flush=True)
    bm = bm25_matrix(indptr, indices, tfs, n_terms=len(vocab))
    df = np.diff(bm.indptr)  # CSC: non-zeros per term column = document frequency
    keep = np.flatnonzero(df >= bm25_min_df)
    bm = bm[:, keep].tocsc()
    terms = list(vocab)
    sparse.save_npz(out_dir / "bm25.npz", bm)
    (out_dir / "bm25_vocab.json").write_text(json.dumps({terms[old]: new for new, old in enumerate(keep)}))

    shutil.copy(model_dir / "phrases.pkl", out_dir / "phrases.pkl")
    KeyedVectors.load(str(model_dir / "vectors.kv")).save(str(out_dir / "vectors.kv"))
    params_path = model_dir / "params.json"
    meta = {
        "model": model_dir.name,
        "model_params": json.loads(params_path.read_text()) if params_path.exists() else {},
        "categories": categories, "products": len(meta_rows), "skipped_products": skipped,
        "part_weights": {"title": part_weights[0], "features_description": part_weights[1], "reviews": part_weights[2]},
        "bm25_title_repeat": bm25_title_repeat, "sif_a": sif_a, "bm25_terms": int(len(keep)),
        "build_seconds": round(time.time() - t0, 1),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    print(meta, flush=True)
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # Defaults are the configuration chosen by dev-split tuning (2026-11-30, pipeline/tune.py):
    # skip-gram window 8 model; product vector = title x8 + reviews x0.25 (features/description unused).
    parser.add_argument("--model", default="sg_w8", help="folder name under artifacts/models")
    parser.add_argument("--name", default=None, help="index folder name (default: settings.index_name)")
    parser.add_argument("--categories", nargs="+", default=CATEGORIES, choices=CATEGORIES)
    parser.add_argument("--w-title", type=float, default=8.0, help="weight of the title in the product vector")
    parser.add_argument("--w-meta", type=float, default=0.0, help="weight of features + description")
    parser.add_argument("--w-reviews", type=float, default=0.25, help="weight of the review text")
    parser.add_argument("--max-products-per-category", type=int, default=None)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = parser.parse_args()
    s = get_settings()
    out = s.artifacts_dir / "index" / (args.name or s.index_name)
    build_index(s.interim_dir, args.categories, s.models_dir / args.model, out,
                part_weights=(args.w_title, args.w_meta, args.w_reviews),
                workers=args.workers, max_products_per_category=args.max_products_per_category)


if __name__ == "__main__":
    main()
