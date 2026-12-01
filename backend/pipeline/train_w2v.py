"""Step 4: train Word2Vec on the corpus.

Saves artifacts/models/<name>/ with vectors.kv, phrases.pkl and params.json.

    python -m pipeline.train_w2v                                # defaults below
    python -m pipeline.train_w2v --name cbow_w5 --sg 0 --window 5
"""
import argparse
import json
import os
import shutil
import time
from pathlib import Path

from gensim.models import Word2Vec

from app.config import get_settings


def train(corpus_path: Path, phrases_path: Path, out_dir: Path, *, sg: int = 1, vector_size: int = 200,
          window: int = 5, negative: int = 10, min_count: int = 5, epochs: int = 5, sample: float = 1e-3,
          workers: int = 1, seed: int = 42) -> dict:
    t0 = time.time()
    model = Word2Vec(corpus_file=str(corpus_path), sg=sg, vector_size=vector_size, window=window,
                     negative=negative, min_count=min_count, epochs=epochs, sample=sample,
                     workers=workers, seed=seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    model.wv.save(str(out_dir / "vectors.kv"))
    shutil.copy(phrases_path, out_dir / "phrases.pkl")
    params = {"sg": sg, "architecture": "skip-gram" if sg else "CBOW", "vector_size": vector_size,
              "window": window, "negative": negative, "min_count": min_count, "epochs": epochs,
              "sample": sample, "seed": seed, "vocab_size": len(model.wv.index_to_key),
              "corpus_words": int(model.corpus_total_words), "train_seconds": round(time.time() - t0, 1)}
    (out_dir / "params.json").write_text(json.dumps(params, indent=2))
    print(params, flush=True)
    return params


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", default="default")
    parser.add_argument("--sg", type=int, default=1, choices=[0, 1], help="1 = skip-gram, 0 = CBOW")
    parser.add_argument("--vector-size", type=int, default=200)
    parser.add_argument("--window", type=int, default=5)
    parser.add_argument("--negative", type=int, default=10)
    parser.add_argument("--min-count", type=int, default=5)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--sample", type=float, default=1e-3)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = parser.parse_args()
    s = get_settings()
    train(s.processed_dir / "corpus.txt", s.processed_dir / "phrases.pkl", s.models_dir / args.name,
          sg=args.sg, vector_size=args.vector_size, window=args.window, negative=args.negative,
          min_count=args.min_count, epochs=args.epochs, sample=args.sample, workers=args.workers)


if __name__ == "__main__":
    main()
