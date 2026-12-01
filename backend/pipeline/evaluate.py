"""Step 6: compute Recall@10 and MRR on the labeled query set.

The query file (eval/queries.jsonl) has one JSON object per line:
  {"id": "q001", "query": "...", "category": "Appliances", "split": "dev", "relevant": ["B0...", ...]}

    python -m pipeline.evaluate --split dev
    python -m pipeline.evaluate --split test --final   # held-out test set: final report only

The 72 test queries are held out: the script refuses --split test/all unless --final is given,
and every result records the label version (checksum of queries.jsonl) it was computed with.
"""
import argparse

from app.config import get_settings
from app.core.metrics import mean
from app.services.evaluation import QUERIES, run_and_save  # noqa: F401  (QUERIES kept for callers)
from app.services.search import SearchService


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    parser.add_argument("--models", nargs="+", default=["bm25", "w2v"], choices=["bm25", "w2v", "sbert"])
    parser.add_argument("--final", action="store_true", help="allow the held-out test split (final report only)")
    args = parser.parse_args()
    if args.split in ("test", "all") and not args.final:
        raise SystemExit("The test split is held out for the final report. Tune on --split dev; "
                         "use --split test --final only once, for the reported numbers.")
    s = get_settings()
    try:
        result, out = run_and_save(SearchService(s.index_dir), s, args.split, args.models)
    except ValueError as e:
        raise SystemExit(str(e))
    print("| Model | Recall@10 | MRR | Recall@10 / ceiling | Queries |\n|---|---:|---:|---:|---:|")
    for m, v in result["summary"].items():
        print(f"| {m} | {v['recall_at_10']:.3f} | {v['mrr']:.3f} | {v['recall_vs_ceiling']:.3f} | {v['queries']} |")
    print(f"Recall@10 ceiling (best possible, given relevant-set sizes): {v['recall_ceiling']:.3f}")
    by = {}
    for r in result["per_query"]:
        by.setdefault((r["model"], r["category"]), []).append(r)
    print("\n| Model | Category | Recall@10 | MRR |\n|---|---|---:|---:|")
    for (m, c), rs in sorted(by.items()):
        print(f"| {m} | {c} | {mean([x['recall_at_10'] for x in rs]):.3f} | {mean([x['reciprocal_rank'] for x in rs]):.3f} |")
    print(f"label version {result['label_version']} · saved {out}")


if __name__ == "__main__":
    main()
