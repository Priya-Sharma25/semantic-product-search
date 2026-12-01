"""Experiment: one joint Word2Vec model vs three per-category models — DEV SPLIT ONLY.

Both setups use the tuned product vectors (title x8 + reviews x0.25, SIF, common component removed)
and the same pooled, rule + override labels as pipeline.tune. Systems:

  joint            joint model, all 126,599 products        (how the app works today)
  joint+filter     joint model, only the query's category   (fair comparison with per-category)
  per-category     the query's category model, only that category's products
  bm25 / bm25+filter   keyword baselines

Per-category search needs to know the query's category; evaluation knows it, a real shopper does not.

    python -m pipeline.percategory
"""
import json
import time
from datetime import datetime

import numpy as np
import yaml
from gensim.models import KeyedVectors
from gensim.models.phrases import FrozenPhrases

from app.config import CATEGORIES, get_settings
from app.core.metrics import mean, recall_at_k, reciprocal_rank
from app.core.vectors import sif_weights
from app.services.search import SearchService
from pipeline.label_queries import is_relevant, load_overrides
from pipeline.tune import DEPTH, EVAL, K, precompute, product_matrix, product_texts, query_vector

CFG = dict(weighting="sif", remove_pc=True, w_title=8, w_meta=0, w_reviews=0.25)
JOINT = "sg_w8"
WORDS = ["light", "quiet", "smooth", "gift", "clean", "charge", "drift", "cast"]


def load(model_dir):
    kv = KeyedVectors.load(str(model_dir / "vectors.kv"), mmap="r")
    return kv, FrozenPhrases.load(str(model_dir / "phrases.pkl")), sif_weights(kv)


def top_k(matrix, qv, rows, asins):
    sc = matrix @ qv
    k = min(DEPTH, len(sc))
    top = np.argpartition(-sc, k - 1)[:k]
    return [asins[rows[i]] for i in top[np.argsort(-sc[top])]]


def main() -> None:
    s = get_settings()
    t0 = time.time()
    specs = {q["id"]: q for q in yaml.safe_load((EVAL / "queries.yaml").read_text())["queries"]}
    dev = [r for r in (json.loads(l) for l in (EVAL / "queries.jsonl").read_text().splitlines() if l.strip())
           if r["split"] == "dev"]
    assert len(dev) == 78
    overrides = load_overrides(EVAL / "label_overrides.csv")
    svc = SearchService(s.index_dir)
    asins = list(svc.products["parent_asin"])
    cat_of = svc.products["category"].to_numpy()
    rows_by_cat = {c: np.flatnonzero(cat_of == c) for c in CATEGORIES}
    texts = product_texts(s.index_dir, s.interim_dir)
    runs = {"bm25": {}, "bm25+filter": {}, "joint": {}, "joint+filter": {}, "per-category": {}}

    for q in dev:
        runs["bm25"][q["id"]] = [r["asin"] for r in svc.search(q["query"], k=DEPTH, model="bm25", with_snippets=False)["results"]]
        runs["bm25+filter"][q["id"]] = [r["asin"] for r in svc.search(q["query"], k=DEPTH, model="bm25", category=q["category"],
                                                                     with_snippets=False)["results"]]

    # ---- joint model: one matrix over all products (PC from all), plus a category-filtered view
    print("[joint] embedding products …", flush=True)
    sums = precompute(s.models_dir / JOINT, texts, workers=11)
    m_all, pc_all = product_matrix(sums, CFG)
    kv, ph, w = load(s.models_dir / JOINT)
    all_rows = np.arange(len(asins))
    for q in dev:
        qv = query_vector(q["query"], kv, ph, w, CFG, pc_all)
        if qv is None:
            runs["joint"][q["id"]] = runs["joint+filter"][q["id"]] = []
            continue
        runs["joint"][q["id"]] = top_k(m_all, qv, all_rows, asins)
        r = rows_by_cat[q["category"]]
        runs["joint+filter"][q["id"]] = top_k(m_all[r], qv, r, asins)
    neighbours = {"joint": {wd: [x for x, _ in kv.most_similar(wd, topn=6)] for wd in WORDS if wd in kv.key_to_index}}
    vocab = {"joint": len(kv.index_to_key)}

    # ---- per-category models: each embeds only its own category's products
    for cat in CATEGORIES:
        mdir = s.models_dir / f"percat_{cat}"
        print(f"[{cat}] embedding products …", flush=True)
        r = rows_by_cat[cat]
        sums_c = precompute(mdir, [texts[i] for i in r], workers=11)
        m_c, pc_c = product_matrix(sums_c, CFG)
        kv_c, ph_c, w_c = load(mdir)
        for q in dev:
            if q["category"] != cat:
                continue
            qv = query_vector(q["query"], kv_c, ph_c, w_c, CFG, pc_c)
            runs["per-category"][q["id"]] = [] if qv is None else top_k(m_c, qv, r, asins)
        neighbours[cat] = {wd: [x for x, _ in kv_c.most_similar(wd, topn=6)] for wd in WORDS if wd in kv_c.key_to_index}
        vocab[cat] = len(kv_c.index_to_key)

    # ---- pooled judging over every system, then metrics
    rel_sets, extra = {}, 0
    for q in dev:
        judged, rel = set(q["judged"]), set(q["relevant"])
        for run in runs.values():
            for a in run[q["id"]]:
                if a not in judged:
                    judged.add(a)
                    extra += 1
                    if overrides.get((q["id"], a), is_relevant(specs[q["id"]], svc.products.iloc[svc.row_of[a]].to_dict())):
                        rel.add(a)
        rel_sets[q["id"]] = rel

    def score(run, qs):
        return {"recall_at_10": round(mean([recall_at_k(run[q["id"]], rel_sets[q["id"]], K) for q in qs]), 4),
                "mrr": round(mean([reciprocal_rank(run[q["id"]], rel_sets[q["id"]], K) for q in qs]), 4),
                "precision_at_10": round(mean([len(set(run[q["id"]][:K]) & rel_sets[q["id"]]) / K for q in qs]), 4)}

    results = {name: {"all": score(run, dev), **{c: score(run, [q for q in dev if q["category"] == c]) for c in CATEGORIES}}
               for name, run in runs.items()}
    out_dir = s.artifacts_dir / "tuning"
    out = out_dir / f"percategory_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps({"split": "dev", "queries": len(dev), "config": CFG, "pooled_extra_judgments": extra,
                               "recall_ceiling": round(mean([min(1.0, K / len(rel_sets[q["id"]])) for q in dev]), 4),
                               "results": results, "vocabulary": vocab, "neighbours": neighbours}, indent=1))
    print(f"\npool widened by {extra} · {time.time() - t0:.0f}s\n| System | Recall@10 | MRR | P@10 |\n|---|---:|---:|---:|")
    for name, r in results.items():
        a = r["all"]
        print(f"| {name} | {a['recall_at_10']:.3f} | {a['mrr']:.3f} | {a['precision_at_10']:.3f} |")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
