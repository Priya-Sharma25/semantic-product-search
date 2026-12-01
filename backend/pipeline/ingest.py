"""Step 2: turn raw JSONL into compact Parquet files per category.

For each category it writes to data/interim/:
  {cat}_products.parquet  products with >= MIN_REVIEWS reviews and a title
  {cat}_reviews.parquet   up to MAX_REVIEWS most helpful reviews per indexed product
  {cat}_train.parquet     a random sample of at most TRAIN_CAP reviews (Word2Vec corpus)
  {cat}_stats.json        counts used by the data report

    python -m pipeline.ingest
"""
import argparse
import heapq
import json
import random
import time
from collections import Counter
from pathlib import Path

import orjson
import pandas as pd

from app.config import CATEGORIES, get_settings
from pipeline.download import raw_paths

TEXT_LIMIT = 1500  # characters kept per review for indexing and display


def _iter_jsonl(path: Path):
    with open(path, "rb") as f:
        for line in f:
            if line.strip():
                yield orjson.loads(line)


def _price(value) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None


def _image(images) -> str | None:
    for img in images or []:
        if isinstance(img, dict):
            url = img.get("large") or img.get("hi_res") or img.get("thumb")
            if url:
                return url
    return None


def _join(value, limit: int = 2000) -> str:
    if isinstance(value, list):
        value = " ".join(str(v) for v in value if v)
    return (value or "")[:limit]


def ingest_category(cat: str, raw_dir: Path, out_dir: Path, *, min_reviews: int, max_reviews: int,
                    train_cap: int, seed: int) -> dict:
    t0 = time.time()
    reviews_path, meta_path = raw_paths(raw_dir, cat)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[{cat}] reading metadata …", flush=True)
    meta = {}
    for m in _iter_jsonl(meta_path):
        title = (m.get("title") or "").strip()
        if not title:
            continue
        meta[m["parent_asin"]] = {
            "parent_asin": m["parent_asin"], "category": cat, "title": title,
            "store": m.get("store") or "", "price": _price(m.get("price")),
            "average_rating": m.get("average_rating"), "rating_number": m.get("rating_number") or 0,
            "features": _join(m.get("features")), "description": _join(m.get("description")),
            "categories": " › ".join(m.get("categories") or []), "image_url": _image(m.get("images")),
        }

    print(f"[{cat}] pass 1: counting reviews per product …", flush=True)
    counts = Counter()
    total = 0
    for r in _iter_jsonl(reviews_path):
        if (r.get("text") or r.get("title")):
            counts[r["parent_asin"]] += 1
            total += 1
    indexable = {a for a, n in counts.items() if n >= min_reviews and a in meta}
    p_train = min(1.0, train_cap / max(total, 1))

    print(f"[{cat}] pass 2: sampling training text and collecting reviews …", flush=True)
    rng = random.Random(seed)
    train_texts: list[str] = []
    heaps: dict[str, list] = {}
    for i, r in enumerate(_iter_jsonl(reviews_path)):
        title, text = (r.get("title") or "").strip(), (r.get("text") or "").strip()
        if not (title or text):
            continue
        full = f"{title}. {text}" if title and text else (title or text)
        if rng.random() < p_train:
            train_texts.append(full)
        asin = r["parent_asin"]
        if asin in indexable:
            item = (int(r.get("helpful_vote") or 0), len(text), i,
                    (float(r.get("rating") or 0), title[:200], text[:TEXT_LIMIT], bool(r.get("verified_purchase"))))
            h = heaps.setdefault(asin, [])
            if len(h) < max_reviews:
                heapq.heappush(h, item)
            elif item[:3] > h[0][:3]:
                heapq.heapreplace(h, item)

    rows = []
    for asin, h in heaps.items():
        for helpful, _, _, (rating, title, text, verified) in sorted(h, reverse=True):
            rows.append((asin, rating, title, text, helpful, verified))
    reviews_df = pd.DataFrame(rows, columns=["parent_asin", "rating", "title", "text", "helpful_vote", "verified_purchase"])
    products_df = pd.DataFrame([{**meta[a], "n_reviews": counts[a]} for a in heaps])
    products_df.to_parquet(out_dir / f"{cat}_products.parquet", index=False)
    reviews_df.to_parquet(out_dir / f"{cat}_reviews.parquet", index=False)
    pd.DataFrame({"text": train_texts}).to_parquet(out_dir / f"{cat}_train.parquet", index=False)

    stats = {
        "category": cat, "reviews_with_text": total, "products_in_meta": len(meta),
        "products_with_reviews": len(counts), "products_indexed": len(products_df),
        "reviews_kept_for_index": len(reviews_df), "train_reviews": len(train_texts),
        "min_reviews": min_reviews, "max_reviews_per_product": max_reviews, "train_cap": train_cap,
        "seconds": round(time.time() - t0, 1),
    }
    (out_dir / f"{cat}_stats.json").write_text(json.dumps(stats, indent=2))
    print(f"[{cat}] done: {stats}", flush=True)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--categories", nargs="+", default=CATEGORIES, choices=CATEGORIES)
    parser.add_argument("--min-reviews", type=int, default=5)
    parser.add_argument("--max-reviews", type=int, default=20, help="reviews kept per product for indexing")
    parser.add_argument("--train-cap", type=int, default=1_000_000, help="max training reviews per category")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    s = get_settings()
    for cat in args.categories:
        ingest_category(cat, s.raw_dir, s.interim_dir, min_reviews=args.min_reviews,
                        max_reviews=args.max_reviews, train_cap=args.train_cap, seed=args.seed)


if __name__ == "__main__":
    main()
