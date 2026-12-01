"""Build the small "lite" index for deployment (Render free tier: 512 MB RAM) and pack it.

  * the most-reviewed products per category (default 6,000 each)
  * the same tuned model and product-vector settings as the full index
  * vocabulary trimmed to the most frequent words (default 40,000); BM25 terms in 3+ products
  * the 10 most helpful reviews per product (full index: 20); fewer stored sentences

Writes artifacts/index/lite/ and deploy/reviewlens-artifacts.tar.gz, which also contains the
full-index dev evaluation and tuning results shown on the dashboard. Upload the archive somewhere
Render can download it (see docs/DEPLOY.md).

    python -m pipeline.build_lite
"""
import argparse
import hashlib
import json
import os
import shutil
import tarfile
import time
from pathlib import Path

import numpy as np
from gensim.models import KeyedVectors

from app.config import BACKEND_DIR, CATEGORIES, get_settings
from app.services.evaluation import latest_result
from pipeline.build_index import build_index


def trim_vocabulary(index_dir: Path, keep: int) -> int:
    kv = KeyedVectors.load(str(index_dir / "vectors.kv"))
    words = kv.index_to_key[:keep]                       # gensim keeps words sorted by frequency
    # Start empty: KeyedVectors(count=n) pre-allocates n blank rows that add_vectors would append to.
    small = KeyedVectors(vector_size=kv.vector_size, dtype=np.float32)
    small.add_vectors(words, kv.vectors[:len(words)].astype(np.float32))
    for w in words:
        small.set_vecattr(w, "count", kv.get_vecattr(w, "count"))
    for f in index_dir.glob("vectors.kv*"):
        f.unlink()
    small.save(str(index_dir / "vectors.kv"))
    return len(words)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="sg_w8")
    ap.add_argument("--per-category", type=int, default=6000)
    ap.add_argument("--vocab", type=int, default=40000)
    ap.add_argument("--reviews", type=int, default=10, help="most helpful reviews used per product (full index: 20)")
    args = ap.parse_args()
    s = get_settings()
    t0 = time.time()
    out = s.artifacts_dir / "index" / "lite"
    build_index(s.interim_dir, CATEGORIES, s.models_dir / args.model, out, part_weights=(8, 0, 0.25),
                max_products_per_category=args.per_category, max_reviews_per_product=args.reviews,
                display_reviews=3, max_sentences=6, bm25_min_df=3,
                workers=max(1, (os.cpu_count() or 2) - 1))
    kept = trim_vocabulary(out, args.vocab)
    # Precompute the Explorer's word map so the server never runs t-SNE (saves memory on Render).
    from app.services.search import SearchService, projection
    (out / "projection.json").write_text(json.dumps(projection(SearchService(out))))
    meta = json.loads((out / "meta.json").read_text())
    meta |= {"lite": True, "vocabulary_kept": kept, "per_category": args.per_category,
             "reviews_per_product": args.reviews}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))

    # ---- pack: lite index + the research results the dashboard displays
    deploy = BACKEND_DIR.parent / "deploy"
    deploy.mkdir(exist_ok=True)
    stage = deploy / "_stage"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "index").mkdir(parents=True)
    shutil.copytree(out, stage / "index" / "lite")
    (stage / "eval").mkdir()
    full = latest_result(s.eval_dir, "default", "dev")
    if full is None:
        raise SystemExit("Run `python -m pipeline.evaluate --split dev` on the full index first.")
    (stage / "eval" / "default_dev_deploy.json").write_text(json.dumps(full))
    (stage / "tuning").mkdir()
    for pattern in ("tune_default-cbow_w5*_short_*.json", "percategory_*.json"):
        files = sorted(s.artifacts_dir.joinpath("tuning").glob(pattern))
        if files:
            shutil.copy(files[-1], stage / "tuning" / files[-1].name)
    archive = deploy / "reviewlens-artifacts.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for item in sorted(stage.iterdir()):
            tar.add(item, arcname=item.name)
    shutil.rmtree(stage)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (deploy / "reviewlens-artifacts.sha256").write_text(digest + "\n")
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"lite index: {meta['products']:,} products, {kept:,} words, {size / 1e6:.0f} MB on disk")
    print(f"archive: {archive} ({archive.stat().st_size / 1e6:.0f} MB) sha256 {digest}")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
