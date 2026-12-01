"""Compare models, evaluation dashboard data, and the embedding explorer."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.metrics import recall_at_k, reciprocal_rank
from app.db import User
from app.deps import get_search, require_analyst
from app.schemas import (AnalogyOut, CompareResponse, EmbeddingInfo, EvalQueryRow, EvalSummary, NeighboursOut,
                         ProjectionPoint)
from app.services import evaluation
from app.services.search import SearchService, analogy, neighbours, projection

router = APIRouter(prefix="/api", tags=["compare · evaluation · explorer"])


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


# ---------------------------------------------------------------- compare
@router.get("/compare", response_model=CompareResponse, summary="BM25 and Word2Vec side by side")
def compare(request: Request, q: str = Query(..., min_length=1, max_length=300), k: int = Query(10, ge=1, le=20),
            svc: SearchService = Depends(get_search)):
    if not q.strip():
        raise HTTPException(status_code=422, detail="Type a few words to compare.")
    labeled = request.app.state.labels.get(_norm(q))
    rel = set(labeled["relevant"]) if labeled else None
    columns, ranked_lists = [], []
    for model in ("w2v", "bm25") + (("sbert",) if svc.sbert is not None else ()):
        res = svc.search(q, k=k, model=model, with_snippets=False)
        ranked = [r["asin"] for r in res["results"]]
        ranked_lists.append(ranked)
        results = [{**{f: r[f] for f in ("asin", "title", "category", "category_label", "store", "price", "rating",
                                         "rating_count", "image_url", "rank", "score")},
                    "relevant": (r["asin"] in rel) if rel is not None else None} for r in res["results"]]
        columns.append({"model": res["model"], "took_ms": res["took_ms"], "results": results,
                        "recall_at_10": round(recall_at_k(ranked, rel, 10), 3) if rel else None,
                        "reciprocal_rank": round(reciprocal_rank(ranked, rel, 10), 3) if rel else None})
    return {"query": q, "labeled_query": labeled["id"] if labeled else None,
            "split": labeled["split"] if labeled else None, "relevant_total": len(rel) if rel else None,
            "columns": columns, "overlap": len(set(ranked_lists[0]) & set(ranked_lists[1]))}


# ---------------------------------------------------------------- evaluation (dev split only)
def _latest(request: Request) -> dict:
    s = request.app.state.settings
    data = evaluation.latest_result(s.eval_dir, s.eval_index_name or s.index_name, "dev")
    if data is None:
        raise HTTPException(status_code=404, detail="No evaluation results yet. An analyst can run one from the dashboard.")
    return data


@router.get("/eval/summary", response_model=EvalSummary, summary="Latest dev-split evaluation")
def eval_summary(request: Request):
    d = _latest(request)
    models = [{"model": m, **{k: v[k] for k in ("recall_at_10", "mrr", "recall_ceiling", "queries", "median_ms") if k in v}}
              for m, v in d["summary"].items()]
    return {"split": d["split"], "created": d.get("created"), "label_version": d.get("label_version"),
            "index": d.get("index"), "models": models, "by_category": d["by_category"], "by_style": d["by_style"],
            "recall_curve": d["recall_curve"],
            "experiments": evaluation.experiments(request.app.state.settings.artifacts_dir / "tuning")}


@router.get("/eval/queries", response_model=list[EvalQueryRow], summary="Per-query results, worst first")
def eval_queries(request: Request):
    rows = _latest(request)["per_query"]
    keep = ("id", "query", "category", "style", "model", "recall_at_10", "reciprocal_rank", "first_hit")
    return sorted(({k: r.get(k) for k in keep} for r in rows), key=lambda r: (r["reciprocal_rank"], r["recall_at_10"]))


@router.post("/eval/run", response_model=EvalSummary, summary="Re-run the dev evaluation (analyst only)")
def eval_run(request: Request, _: User = Depends(require_analyst), svc: SearchService = Depends(get_search)):
    if not request.app.state.settings.allow_eval_run:
        raise HTTPException(status_code=403, detail="Evaluation runs are turned off on this server. Run them locally.")
    # Only the dev split can be evaluated from the app; the test split is reserved for the final report.
    models = ["bm25", "w2v"] + (["sbert"] if svc.sbert is not None else [])
    evaluation.run_and_save(svc, request.app.state.settings, "dev", models)
    return eval_summary(request)


# ---------------------------------------------------------------- embedding explorer
@router.get("/embeddings/neighbors", response_model=NeighboursOut, summary="Nearest words")
def embedding_neighbours(word: str = Query(..., min_length=1, max_length=60), k: int = Query(10, ge=1, le=30),
                         svc: SearchService = Depends(get_search)):
    out = neighbours(svc, word, k)
    if out is None:
        raise HTTPException(status_code=404, detail=f"'{word}' is not in the model's vocabulary.")
    return {"word": word, "neighbours": out}


@router.get("/embeddings/analogy", response_model=AnalogyOut, summary="Vector arithmetic: positive − negative")
def embedding_analogy(positive: list[str] = Query(..., min_length=1, max_length=3),
                      negative: list[str] = Query([], max_length=3), k: int = Query(5, ge=1, le=20),
                      svc: SearchService = Depends(get_search)):
    out = analogy(svc, positive, negative, k)
    if out is None:
        missing = [w for w in positive + negative if w.strip().lower().replace(" ", "_") not in svc.kv.key_to_index]
        raise HTTPException(status_code=404, detail=f"Not in the vocabulary: {', '.join(missing) or 'no words given'}.")
    return {"positive": positive, "negative": negative, "results": out}


@router.get("/embeddings/projection", response_model=list[ProjectionPoint], summary="2-D map of words")
def embedding_projection(svc: SearchService = Depends(get_search)):
    return projection(svc)


@router.get("/embeddings/info", response_model=EmbeddingInfo, summary="Model settings")
def embedding_info(svc: SearchService = Depends(get_search)):
    return {"model": svc.meta.get("model_params", {}), "vocabulary": len(svc.kv.index_to_key),
            "vector_size": int(svc.kv.vector_size), "part_weights": svc.meta.get("part_weights")}
