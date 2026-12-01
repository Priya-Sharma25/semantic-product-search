"""Build relevance labels for the evaluation queries (TREC-style pooling + written rules).

For every query in eval/queries.yaml:
  1. Pool the top POOL_DEPTH products from each model (BM25, Word2Vec, and any extra index).
  2. Label each pooled product relevant / not relevant with the query's metadata rule.
  3. Apply human overrides from eval/label_overrides.csv (they always win over the rule).

Each query keeps a fixed dev/test split, written in queries.yaml.

Writes:
  eval/queries.jsonl        labeled queries used by pipeline.evaluate and the dashboard
  eval/review_sample.csv    a 30-query sample for a human to check the rule labels

    python -m pipeline.label_queries
    python -m pipeline.label_queries --extra-index cbow_w8   # widen the pool with another index

Judging principle (agreed with the human reviewer, 2026-11-30)
  * The title (or category path) must confirm the requested product TYPE.
  * Performance / finish / size / quality claims that titles rarely state (waterproof, non-sticky,
    no white cast, compact ...) are listed in `soft` and are not required.
  * A title that CONTRADICTS the request (wired vs wireless) is still not relevant (`conflicts`).
  * Products of a different type stay not relevant, even close accessories (`not_types`,
    `accessory_check`, and `repair` queries where only repair parts count, not whole appliances).
  * Ingredients, platform or brand fit, purpose or target (for frizz, for men, PS4) stay required.
"""
import argparse
import csv
import json
import random
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import yaml

from app.config import BACKEND_DIR, get_settings
from app.services.search import SearchService

EVAL_DIR = BACKEND_DIR / "eval"
POOL_DEPTH = 30
PARTS_RE = re.compile(r"(?<![a-z])(replacement|parts?)(?![a-z])")
# The title's head segment names the product itself: "Charger for Xbox Controller" is a charger.
HEAD_SPLIT_RE = re.compile(r",|\(|\s[|\u2013-]\s|\bfor\b|\bwith\b|\bcompatible\b")
# "washer AND spin dryer": a noun joined to the type by and/&/+ is part of a combo, not a different type
COMBO_RE = re.compile(r"\s(?:and|&|\+)\s")
# Nouns that make a product an accessory when they head the title (used by `accessory_check`).
ACCESSORY_NOUNS = ["charger", "charging", "cable", "case", "cover", "skin", "stand", "mount", "holder", "mat", "pad",
                   "cleaner", "bag", "pouch", "hose", "rack", "filter", "adapter", "grip", "cap", "sticker", "shell",
                   "strap", "lens", "cushion", "organizer", "tray", "sponge", "remover", "refill", "dongle",
                   "receiver", "button"]
# Whole appliances: for `repair` queries a title headed by one of these is a replacement unit, not a part.
WHOLE_UNITS = ["dryer", "washer", "washing machine", "dishwasher", "refrigerator", "fridge", "freezer", "stove",
               "stovetop", "range", "oven", "cooktop", "humidifier", "ice maker", "coffee maker", "microwave"]


@lru_cache(maxsize=None)
def _term_re(term: str) -> re.Pattern:
    """Whole-word match. 'filter' also matches 'filters'; digits may touch a word ('15pcs', 'spf50');
    'ice maker' also matches 'ice-maker'; a trailing * is a prefix match ('moistur*')."""
    t = str(term).lower().strip()
    prefix = t.endswith("*")
    t = t.rstrip("*")
    body = r"[\s\-]*".join(re.escape(w) for w in t.split())
    tail = r"[a-z0-9\-]*" if prefix else r"(?:e?s)?"
    return re.compile(rf"(?<![a-z]){body}{tail}(?![a-z])")


def _split_path(categories: str | None) -> tuple[str, str]:
    """(path without its root category, most specific category). The root ('Appliances') is not evidence."""
    parts = [p for p in (categories or "").lower().split(" \u203a ") if p]
    return " \u203a ".join(parts[1:]), (parts[-1] if parts else "")


def _term_hits(term, title: str, path: str, leaf: str) -> bool:
    term = str(term)
    if term.startswith("leaf:"):
        return bool(_term_re(term[5:]).search(leaf))
    if term.startswith("path:"):
        return bool(_term_re(term[5:]).search(path))
    return bool(_term_re(term).search(title) or _term_re(term).search(path))


def _head(title: str) -> str:
    return HEAD_SPLIT_RE.split(title)[0]


def _last(pattern: re.Pattern, text: str):
    hits = list(pattern.finditer(text))
    return hits[-1] if hits else None


def _heads_with(head: str, nouns: list[str], type_terms: list) -> bool:
    """True if one of `nouns` is the product itself rather than the requested type.

    English titles end the product name with its head noun, so LAST occurrences are compared:
    "makeup brush cleaning MAT" -> mat (a different type); "replacement refrigerator water FILTER"
    -> filter (the requested type). A noun joined to the type by and/&/+ ("washer and spin dryer")
    belongs to a combo product and does not change the type. If the type word is absent from the
    head, a listed noun there names the product ("CHARGER for xbox controller")."""
    found = [m for n in nouns for m in [_last(_term_re(n), head)] if m]
    if not found:
        return False
    tmatch = [m for t in type_terms if not str(t).startswith(("leaf:", "path:"))
              for m in [_last(_term_re(t), head)] if m]
    if not tmatch:
        return True
    t_last = max(tmatch, key=lambda m: m.start())
    for m in found:
        if m.start() <= t_last.start():
            continue
        if COMBO_RE.search(head[t_last.end():m.start()]):
            continue
        return True
    return False


def is_relevant(spec: dict, product: dict) -> bool:
    """Apply a query's metadata rule to one product (title + category path only, never reviews)."""
    if product["category"] != spec["category"]:
        return False
    title = (product.get("title") or "").lower()
    path, leaf = _split_path(product.get("categories"))
    groups = spec["match"]
    soft = set(spec.get("soft", []))
    required = [(i, g) for i, g in enumerate(groups) if i not in soft]

    if spec.get("no_parts") and PARTS_RE.search(title):
        return False
    if any(_term_hits(t, title, "", leaf) for t in spec.get("exclude", [])):
        return False
    # The TITLE must confirm the product type (group 0); the category path may confirm context
    # words in the other groups ("refrigerator" for a door handle filed under Refrigerator Parts).
    if not all(any(_term_hits(t, title, "" if i == 0 else path, leaf) for t in g) for i, g in required):
        return False
    # A contradicting word counts only when the title does not also state what was asked.
    stated = any(_term_re(t).search(title) for g in groups[1:] for t in g if not str(t).startswith(("leaf:", "path:")))
    if not stated and any(_term_re(c).search(title) for c in spec.get("conflicts", [])):
        return False

    head, type_terms = _head(title), groups[0]
    if _heads_with(head, spec.get("not_types", []), type_terms):
        return False
    if spec.get("accessory_check"):
        own = " ".join(str(t) for t in groups[0]).lower()   # only TYPE words excuse an accessory noun
        accessories = [a for a in ACCESSORY_NOUNS if not _term_re(a).search(own)]
        if _heads_with(head, accessories, type_terms):
            return False
    if spec.get("repair") and _heads_with(head, WHOLE_UNITS, type_terms):
        return False
    return True


def assign_splits(specs: list[dict]) -> None:
    """Fill in a split only where queries.yaml has none (alternating within category and style).
    All 150 queries have a pinned split, so this never moves an existing query."""
    counter = defaultdict(int)
    for s in specs:
        key = (s["category"], s["style"])
        s.setdefault("split", "dev" if counter[key] % 2 == 0 else "test")
        counter[key] += 1


def load_overrides(path: Path) -> dict[tuple[str, str], bool]:
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {(r["query_id"], r["asin"]): r["label"].strip().lower() == "relevant" for r in csv.DictReader(f)}


def build(services: dict[str, SearchService], specs: list[dict],
          overrides: dict[tuple[str, str], bool] | None = None,
          previous: dict[str, list[str]] | None = None) -> list[dict]:
    """Pool and label every query. `previous` holds earlier pools (query id -> judged asins):
    pools only ever grow, so a product judged once stays judged when models change."""
    overrides = overrides or {}
    previous = previous or {}
    base = next(iter(services.values()))
    out = []
    for s in specs:
        pool: dict[str, int] = {a: i for i, a in enumerate(previous.get(s["id"], []))}
        for name, svc in services.items():
            for model in ("bm25", "w2v", "sbert"):
                if model == "bm25" and name != "default":
                    continue
                if model == "sbert" and getattr(svc, "sbert", None) is None:
                    continue
                res = svc.search(s["query"], k=POOL_DEPTH, model=model, with_snippets=False)
                for r in res["results"]:
                    pool.setdefault(r["asin"], len(pool))
        relevant, rule_relevant, judged = [], [], []
        for asin in pool:
            row = base.row_of.get(asin)
            if row is None:
                continue
            p = base.products.iloc[row].to_dict()
            rule = is_relevant(s, p)
            rel = overrides.get((s["id"], asin), rule)
            judged.append(asin)
            if rule:
                rule_relevant.append(asin)
            if rel:
                relevant.append(asin)
        out.append({k: s[k] for k in ("id", "query", "category", "style", "split")}
                   | {"relevant": relevant, "rule_relevant": rule_relevant, "judged": judged, "pool_size": len(judged)})
    return out


def write_review_sample(rows: list[dict], base: SearchService, path: Path, per_category: int = 10,
                        per_query: int = 8, seed: int = 7) -> None:
    """Sample products for human review. Both the selection and the rule_label column use the
    rule decision alone (before manual overrides), so reviewers always judge what the rules said."""
    rng = random.Random(seed)
    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(r)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query_id", "asin", "query", "product_title", "category_path", "rule_label", "your_label (leave blank if you agree)", "note"])
        for cat, qs in by_cat.items():
            for q in rng.sample(qs, min(per_category, len(qs))):
                rule_rel = set(q["rule_relevant"])
                rel, non = list(q["rule_relevant"]), [a for a in q["judged"] if a not in rule_rel]
                pick = rng.sample(rel, min(per_query // 2, len(rel)))
                pick += rng.sample(non, min(per_query - len(pick), len(non)))
                rng.shuffle(pick)
                for asin in pick:
                    p = base.products.iloc[base.row_of[asin]]
                    w.writerow([q["id"], asin, q["query"], p["title"], p["categories"] or "",
                                "relevant" if asin in rule_rel else "not relevant", "", ""])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--extra-index", nargs="*", default=[], help="other index names to add to the pool")
    args = parser.parse_args()
    s = get_settings()
    specs = yaml.safe_load((EVAL_DIR / "queries.yaml").read_text())["queries"]
    ids = [q["id"] for q in specs]
    assert len(ids) == len(set(ids)), "duplicate query ids"
    assign_splits(specs)
    services = {"default": SearchService(s.artifacts_dir / "index" / "default")}
    for name in args.extra_index:
        services[name] = SearchService(s.artifacts_dir / "index" / name)
    overrides = load_overrides(EVAL_DIR / "label_overrides.csv")
    previous = {}
    if (EVAL_DIR / "queries.jsonl").exists():
        for line in (EVAL_DIR / "queries.jsonl").read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                previous[r["id"]] = r["judged"]
    rows = build(services, specs, overrides, previous)
    with open(EVAL_DIR / "queries.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    write_review_sample(rows, services["default"], EVAL_DIR / "review_sample.csv")

    n_rel = [len(r["relevant"]) for r in rows]
    empty = [r["id"] for r in rows if not r["relevant"]]
    print(f"applied {len(overrides)} manual overrides")
    print(f"{len(rows)} queries · pool size avg {sum(r['pool_size'] for r in rows) / len(rows):.1f} · "
          f"relevant per query: median {sorted(n_rel)[len(n_rel) // 2]}, min {min(n_rel)}, max {max(n_rel)}")
    if empty:
        print("queries with no relevant product in the pool:", ", ".join(empty))


if __name__ == "__main__":
    main()
