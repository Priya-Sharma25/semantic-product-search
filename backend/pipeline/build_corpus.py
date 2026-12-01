"""Step 3: tokenize the training reviews and learn common phrases.

Writes to data/processed/:
  tokens.txt    one tokenized review per line (intermediate)
  corpus.txt    the same with phrases joined, e.g. "white_cast"  (Word2Vec input)
  phrases.pkl   the frozen phrase model, reused for products and queries

    python -m pipeline.build_corpus
"""
import argparse
import os
import time
from multiprocessing import Pool
from pathlib import Path

import pandas as pd
from gensim.models.phrases import ENGLISH_CONNECTOR_WORDS, Phrases
from gensim.models.word2vec import LineSentence

from app.config import CATEGORIES, get_settings
from app.core.text import tokenize


def _tokenize_batch(texts: list[str]) -> list[str]:
    return [" ".join(tokenize(t)) for t in texts]


def build_corpus(train_files: list[Path], out_dir: Path, *, phrase_min_count: int = 30,
                 phrase_threshold: float = 10.0, workers: int = 1, batch: int = 5000) -> dict:
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    tokens_path, corpus_path = out_dir / "tokens.txt", out_dir / "corpus.txt"

    n_docs = 0
    with open(tokens_path, "w", encoding="utf-8") as out:
        for f in train_files:
            texts = pd.read_parquet(f)["text"].tolist()
            batches = [texts[i:i + batch] for i in range(0, len(texts), batch)]
            print(f"tokenizing {f.name}: {len(texts):,} reviews", flush=True)
            if workers > 1:
                with Pool(workers) as pool:
                    results = pool.imap(_tokenize_batch, batches)
                    for lines in results:
                        for line in lines:
                            if line:
                                out.write(line + "\n")
                                n_docs += 1
            else:
                for lines in map(_tokenize_batch, batches):
                    for line in lines:
                        if line:
                            out.write(line + "\n")
                            n_docs += 1

    print("learning phrases …", flush=True)
    phrases = Phrases(LineSentence(str(tokens_path)), min_count=phrase_min_count,
                      threshold=phrase_threshold, connector_words=ENGLISH_CONNECTOR_WORDS)
    frozen = phrases.freeze()
    frozen.save(str(out_dir / "phrases.pkl"))

    print("writing corpus with phrases …", flush=True)
    n_tokens = 0
    with open(tokens_path, encoding="utf-8") as src, open(corpus_path, "w", encoding="utf-8") as out:
        for line in src:
            toks = list(frozen[line.split()])
            n_tokens += len(toks)
            out.write(" ".join(toks) + "\n")
    tokens_path.unlink()
    stats = {"documents": n_docs, "tokens": n_tokens, "phrases": len(frozen.phrasegrams),
             "seconds": round(time.time() - t0, 1)}
    print(stats, flush=True)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--categories", nargs="+", default=CATEGORIES, choices=CATEGORIES)
    parser.add_argument("--phrase-min-count", type=int, default=30)
    parser.add_argument("--phrase-threshold", type=float, default=10.0)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = parser.parse_args()
    s = get_settings()
    files = [s.interim_dir / f"{c}_train.parquet" for c in args.categories]
    build_corpus(files, s.processed_dir, phrase_min_count=args.phrase_min_count,
                 phrase_threshold=args.phrase_threshold, workers=args.workers)


if __name__ == "__main__":
    main()
