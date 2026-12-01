"""Evaluation: Recall@10, MRR, Recall@K curve and breakdowns on the labeled query set, plus readers
for saved evaluation and tuning results (used by the dashboard and by pipeline.evaluate)."""
import glob
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from app.config import BACKEND_DIR
from app.core.metrics import mean, recall_at_k, reciprocal_rank
from app.services.search import SearchService

QUERIES = BACKEND_DIR / "eval" / "queries.jsonl"


def label_version(path: Path = QUERIES) -> str:
    """Short checksum of the labels file, recorded with every evaluation result."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def load_queries(path: Path, split: str | None) -> list[dict]:
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return [q for q in rows if q.get("relevant") and (split in (None, "all") or q.get("split") == split)]


CURVE_K = 20


def evaluate(service: SearchService, queries: list[dict], models: list[str], k: int = 10) -> dict:
    """Recall@k and MRR per model, plus per-query rows, a Recall@K curve (K = 1..20) and
    breakdowns by category and query style. Used by the CLI and by POST /api/eval/run."""
    summary, per_query, curve, by_category, by_style = {}, [], {}, {}, {}
    for model in models:
        recalls, rrs, latencies, curves = [], [], [], []
        groups_c, groups_s = {}, {}
        for q in queries:
            t0 = time.perf_counter()
            res = service.search(q["query"], k=CURVE_K, model=model, with_snippets=False)
            latencies.append((time.perf_counter() - t0) * 1000)
            ranked = [r["asin"] for r in res["results"]]
            rel = set(q["relevant"])
            rec, rr = recall_at_k(ranked, rel, k), reciprocal_rank(ranked, rel, k)
            first = next((i for i, a in enumerate(ranked[:k], start=1) if a in rel), None)
            recalls.append(rec)
            rrs.append(rr)
            curves.append([recall_at_k(ranked, rel, kk) for kk in range(1, CURVE_K + 1)])
            groups_c.setdefault(q.get("category"), []).append((rec, rr))
            groups_s.setdefault(q.get("style"), []).append((rec, rr))
            per_query.append({"id": q["id"], "query": q["query"], "category": q.get("category"), "style": q.get("style"),
                              "model": model, "recall_at_10": rec, "reciprocal_rank": rr, "first_hit": first,
                              "top10": ranked[:k], "top20": ranked})
        ceiling = mean([min(1.0, k / len(q["relevant"])) for q in queries])
        summary[model] = {"recall_at_10": round(mean(recalls), 4), "mrr": round(mean(rrs), 4),
                          "recall_ceiling": round(ceiling, 4), "recall_vs_ceiling": round(mean(recalls) / ceiling, 4),
                          "queries": len(queries), "median_ms": round(sorted(latencies)[len(latencies) // 2], 1)}
        curve[model] = [round(mean([c[i] for c in curves]), 4) for i in range(CURVE_K)]
        by_category[model] = {c: {"recall_at_10": round(mean([x[0] for x in v]), 4), "mrr": round(mean([x[1] for x in v]), 4),
                                  "queries": len(v)} for c, v in groups_c.items()}
        by_style[model] = {st: {"recall_at_10": round(mean([x[0] for x in v]), 4), "mrr": round(mean([x[1] for x in v]), 4),
                                "queries": len(v)} for st, v in groups_s.items()}
    return {"summary": summary, "per_query": per_query, "recall_curve": curve,
            "by_category": by_category, "by_style": by_style}


def run_and_save(service: SearchService, settings, split: str, models: list[str]) -> tuple[dict, Path]:
    queries = load_queries(QUERIES, split)
    if not queries:
        raise ValueError(f"No labeled queries for split '{split}' in {QUERIES}.")
    result = evaluate(service, queries, models)
    result |= {"split": split, "index": settings.index_name, "label_version": label_version(),
               "created": datetime.now(timezone.utc).isoformat()}
    settings.eval_dir.mkdir(parents=True, exist_ok=True)
    out = settings.eval_dir / f"{settings.index_name}_{split}_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(result, indent=2))
    return result, out



def latest_result(eval_dir: Path, index_name: str, split: str = "dev") -> dict | None:
    files = sorted(glob.glob(str(eval_dir / f"{index_name}_{split}_*.json")))
    for f in reversed(files):
        data = json.loads(Path(f).read_text())
        if "recall_curve" in data:          # older result files have no curve; skip them
            return data
    return None


def experiments(tuning_dir: Path) -> list[dict]:
    """Model-variant and joint vs per-category comparisons from pipeline.tune / pipeline.percategory."""
    out = []
    variants = sorted(glob.glob(str(tuning_dir / "tune_default-cbow_w5*_short_*.json")))
    if variants:
        data = json.loads(Path(variants[-1]).read_text())
        rows = []
        for r in data["results"]:
            name = r["system"]
            if name == "bm25":
                rows.append({"system": "BM25", **{k: r[k] for k in ("recall_at_10", "mrr", "precision_at_10")}})
            elif name.endswith("|sif|pc=on|t8|m0|r0.25"):
                rows.append({"system": name.split("|")[0], **{k: r[k] for k in ("recall_at_10", "mrr", "precision_at_10")}})
        out.append({"id": "variants", "title": "Word2Vec variants (title ×8 + reviews ×0.25)", "rows": rows})
    percat = sorted(glob.glob(str(tuning_dir / "percategory_*.json")))
    if percat:
        data = json.loads(Path(percat[-1]).read_text())
        rows = [{"system": name, **{k: r["all"][k] for k in ("recall_at_10", "mrr", "precision_at_10")}}
                for name, r in data["results"].items()]
        out.append({"id": "percategory", "title": "One joint model vs per-category models", "rows": rows})
    return out
