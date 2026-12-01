"""Tuning experiments — DEV SPLIT ONLY.

Compares product-vector settings (and, with --models, different Word2Vec models) without rebuilding
the search index. For every product it precomputes word-vector sums for three parts of its text
(title, features+description, reviews), so any weighting can be scored in seconds:

    v_product = sum_c w_c * S_c / sum_c w_c * n_c          (c = title, meta, reviews)

with S_c the (SIF-weighted or plain) sum of word vectors and n_c the token count. Default index
settings correspond to w_title=2, w_meta=1, w_reviews=1, SIF weighting, common component removed.

Fair evaluation: the top 30 of EVERY configuration (plus BM25) are pooled; products not judged yet
are labeled with the same rules + human overrides as eval/queries.jsonl, and all configurations
are scored against the same relevant sets. The test split is never loaded.

    python -m pipeline.tune                       # product-vector grid on the default model
    python -m pipeline.tune --models default cbow_w5 sg_w3 --grid best
"""
import argparse
import itertools
import json
import os
import time
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from gensim.models import KeyedVectors
from gensim.models.phrases import FrozenPhrases

from app.config import BACKEND_DIR, get_settings
from app.core.metrics import mean, recall_at_k, reciprocal_rank
from app.core.text import tokenize
from app.core.vectors import first_component, normalize, remove_component, sif_weights
from app.services.search import SearchService
from pipeline.label_queries import is_relevant, load_overrides

EVAL = BACKEND_DIR / "eval"
DEPTH, K = 30, 10
PARTS = ("title", "meta", "reviews")
_W: dict = {}


# ---------------------------------------------------------------- precompute per-product sums
def _init(model_dir: str, a: float) -> None:
    kv = KeyedVectors.load(str(Path(model_dir) / "vectors.kv"), mmap="r")
    _W.update(kv=kv, ph=FrozenPhrases.load(str(Path(model_dir) / "phrases.pkl")), w=sif_weights(kv, a))


def _sum_batch(batch: list[tuple[str, str, str]]):
    kv, ph, w = _W["kv"], _W["ph"], _W["w"]
    k2i, d = kv.key_to_index, kv.vector_size
    sif = np.zeros((len(batch), 3, d), np.float32)
    plain = np.zeros((len(batch), 3, d), np.float32)
    n = np.zeros((len(batch), 3), np.float32)
    for i, texts in enumerate(batch):
        for c, text in enumerate(texts):
            idx = [k2i[t] for t in ph[tokenize(text)] if t in k2i]
            if idx:
                v = kv.vectors[idx]
                sif[i, c] = (v * w[idx, None]).sum(0)
                plain[i, c] = v.sum(0)
                n[i, c] = len(idx)
    return sif, plain, n


def product_texts(index_dir: Path, interim_dir: Path) -> list[tuple[str, str, str]]:
    """(title, features+description, reviews) for every indexed product, in index row order."""
    products = pd.read_parquet(index_dir / "products.parquet", columns=["parent_asin", "category"])
    texts = {}
    for cat in products["category"].unique():
        meta = pd.read_parquet(interim_dir / f"{cat}_products.parquet", columns=["parent_asin", "title", "features", "description"])
        rev = pd.read_parquet(interim_dir / f"{cat}_reviews.parquet", columns=["parent_asin", "text"])
        joined = rev.groupby("parent_asin", sort=False)["text"].apply(lambda s: " \n ".join(s))
        for r in meta.itertuples(index=False):
            texts[r.parent_asin] = (r.title or "", f"{r.features or ''} \n {r.description or ''}", joined.get(r.parent_asin, ""))
    return [texts[a] for a in products["parent_asin"]]


def precompute(model_dir: Path, texts, workers: int, a: float = 1e-3):
    batches = [texts[i:i + 500] for i in range(0, len(texts), 500)]
    if workers > 1:
        with Pool(workers, _init, (str(model_dir), a)) as pool:
            parts = pool.map(_sum_batch, batches)
    else:
        _init(str(model_dir), a)
        parts = list(map(_sum_batch, batches))
    return tuple(np.concatenate(x) for x in zip(*parts))


# ---------------------------------------------------------------- configurations
def product_matrix(sums, cfg):
    sif, plain, n = sums
    s = sif if cfg["weighting"] == "sif" else plain
    w = np.array([cfg["w_title"], cfg["w_meta"], cfg["w_reviews"]], np.float32)
    num = (s * w[None, :, None]).sum(1)
    den = (n * w[None, :]).sum(1, keepdims=True)
    m = num / np.maximum(den, 1e-9)
    pc = first_component(m) if cfg["remove_pc"] else None
    if pc is not None:
        m = remove_component(m, pc)
    return normalize(m).astype(np.float32), pc


def query_vector(text, kv, ph, weights, cfg, pc):
    k2i = kv.key_to_index
    idx = [k2i[t] for t in ph[tokenize(text)] if t in k2i]
    if not idx:
        return None
    v = kv.vectors[idx]
    q = ((v * weights[idx, None]).sum(0) if cfg["weighting"] == "sif" else v.sum(0)) / len(idx)
    if pc is not None:
        q = remove_component(q, pc)
    return normalize(q).astype(np.float32)


def grid(kind: str) -> list[dict]:
    if kind == "best":
        return [dict(weighting="sif", remove_pc=True, w_title=2, w_meta=1, w_reviews=1)]
    if kind == "short":   # current index settings + the strongest settings from the full grid
        return [dict(weighting="sif", remove_pc=True, w_title=2, w_meta=1, w_reviews=1),
                dict(weighting="sif", remove_pc=True, w_title=8, w_meta=0, w_reviews=0.25),
                dict(weighting="sif", remove_pc=True, w_title=8, w_meta=0, w_reviews=0.5),
                dict(weighting="sif", remove_pc=True, w_title=1, w_meta=0, w_reviews=0)]
    keys = dict(weighting=["sif", "mean"], remove_pc=[True, False], w_title=[1, 2, 4, 8],
                w_meta=[0, 1], w_reviews=[0, 0.25, 0.5, 1])
    return [dict(zip(keys, vals)) for vals in itertools.product(*keys.values())]


def name_of(model: str, cfg: dict) -> str:
    return (f"{model}|{cfg['weighting']}|pc={'on' if cfg['remove_pc'] else 'off'}|"
            f"t{cfg['w_title']}|m{cfg['w_meta']}|r{cfg['w_reviews']}")


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", default=["default"])
    ap.add_argument("--grid", default="full", choices=["full", "short", "best"])
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = ap.parse_args()
    s = get_settings()
    t0 = time.time()

    specs = {q["id"]: q for q in yaml.safe_load((EVAL / "queries.yaml").read_text())["queries"]}
    labels = [json.loads(l) for l in (EVAL / "queries.jsonl").read_text().splitlines() if l.strip()]
    dev = [r for r in labels if r["split"] == "dev"]          # the test split is never used here
    assert len(dev) == 78, len(dev)
    overrides = load_overrides(EVAL / "label_overrides.csv")

    svc = SearchService(s.index_dir)                          # product table + BM25 baseline
    products = svc.products
    runs: dict[str, dict[str, list[str]]] = {}
    runs["bm25"] = {q["id"]: [r["asin"] for r in svc.search(q["query"], k=DEPTH, model="bm25", with_snippets=False)["results"]]
                    for q in dev}
    texts = product_texts(s.index_dir, s.interim_dir)
    configs = grid(args.grid)

    for model in args.models:
        mdir = s.models_dir / model
        print(f"[{model}] precomputing product sums …", flush=True)
        sums = precompute(mdir, texts, args.workers)
        kv = KeyedVectors.load(str(mdir / "vectors.kv"), mmap="r")
        ph = FrozenPhrases.load(str(mdir / "phrases.pkl"))
        weights = sif_weights(kv)
        for cfg in configs:
            m, pc = product_matrix(sums, cfg)
            run = {}
            for q in dev:
                qv = query_vector(q["query"], kv, ph, weights, cfg, pc)
                if qv is None:
                    run[q["id"]] = []
                    continue
                sc = m @ qv
                top = np.argpartition(-sc, DEPTH)[:DEPTH]
                run[q["id"]] = [products.iat[i, 0] for i in top[np.argsort(-sc[top])]]
            runs[name_of(model, cfg)] = run
        print(f"[{model}] {len(configs)} configurations retrieved ({time.time() - t0:.0f}s)", flush=True)

    # ---- pooled judging: existing judgments + every system's top 30, labeled by rules + overrides
    rel_sets, extra_judged = {}, 0
    for q in dev:
        judged = set(q["judged"])
        rel = set(q["relevant"])
        for run in runs.values():
            for a in run[q["id"]]:
                if a not in judged:
                    judged.add(a)
                    extra_judged += 1
                    row = svc.row_of[a]
                    if overrides.get((q["id"], a), is_relevant(specs[q["id"]], products.iloc[row].to_dict())):
                        rel.add(a)
        rel_sets[q["id"]] = rel

    results = []
    for name, run in runs.items():
        rec = [recall_at_k(run[q["id"]], rel_sets[q["id"]], K) for q in dev]
        rr = [reciprocal_rank(run[q["id"]], rel_sets[q["id"]], K) for q in dev]
        p10 = [len(set(run[q["id"]][:K]) & rel_sets[q["id"]]) / K for q in dev]   # independent of pool size
        results.append({"system": name, "recall_at_10": round(mean(rec), 4), "mrr": round(mean(rr), 4),
                        "precision_at_10": round(mean(p10), 4)})
    results.sort(key=lambda r: (-r["recall_at_10"], -r["mrr"]))
    ceiling = mean([min(1.0, K / len(rel_sets[q["id"]])) for q in dev])

    out_dir = s.artifacts_dir / "tuning"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"tune_{'-'.join(args.models)}_{args.grid}_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps({"split": "dev", "queries": len(dev), "pooled_extra_judgments": extra_judged,
                               "recall_ceiling": round(ceiling, 4), "results": results,
                               "relevant_per_query": {k: len(v) for k, v in rel_sets.items()}}, indent=1))
    print(f"\npool widened by {extra_judged} judgments · Recall@10 ceiling {ceiling:.3f} · {time.time() - t0:.0f}s")
    print("| System | Recall@10 | MRR | P@10 |\n|---|---:|---:|---:|")
    for r in results[:15]:
        print(f"| {r['system']} | {r['recall_at_10']:.3f} | {r['mrr']:.3f} | {r['precision_at_10']:.3f} |")
    for r in results:
        if r["system"] == "bm25" or r["system"].endswith("|sif|pc=on|t2|m1|r1"):
            print(f"| {r['system']} (reference) | {r['recall_at_10']:.3f} | {r['mrr']:.3f} | {r['precision_at_10']:.3f} |")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
