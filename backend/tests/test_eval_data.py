"""Integrity tests for the evaluation data in backend/eval (labels, splits, overrides)."""
import csv
import json

import pytest
import yaml

from app.config import BACKEND_DIR, get_settings
from pipeline.label_queries import is_relevant

EVAL = BACKEND_DIR / "eval"
SPECS = yaml.safe_load((EVAL / "queries.yaml").read_text())["queries"]
LABELS = {json.loads(l)["id"]: json.loads(l) for l in (EVAL / "queries.jsonl").read_text().splitlines() if l.strip()}
OVERRIDES = list(csv.DictReader(open(EVAL / "label_overrides.csv", encoding="utf-8")))


def test_query_set_shape():
    ids = [q["id"] for q in SPECS]
    assert len(ids) == 150 and len(set(ids)) == 150
    for cat in ("All_Beauty", "Appliances", "Video_Games"):
        assert sum(q["category"] == cat for q in SPECS) == 50


def test_splits_are_pinned_and_frozen():
    frozen = json.loads((EVAL / "splits_frozen.json").read_text())
    assert len(frozen["dev"]) == 78 and len(frozen["test"]) == 72
    for q in SPECS:
        assert q["split"] in frozen and q["id"] in frozen[q["split"]], f"{q['id']} moved split"
        assert LABELS[q["id"]]["split"] == q["split"]


def test_every_override_is_in_effect():
    for o in OVERRIDES:
        assert (o["asin"] in LABELS[o["query_id"]]["relevant"]) == (o["label"] == "relevant"), o


def test_overrides_are_unique_and_typed():
    keys = [(o["query_id"], o["asin"]) for o in OVERRIDES]
    assert len(keys) == len(set(keys))
    assert {o["kind"] for o in OVERRIDES} <= {"correction", "confirmation"}


def test_every_query_has_enough_relevant_products():
    assert all(len(r["relevant"]) >= 3 for r in LABELS.values())


@pytest.fixture(scope="module")
def products():
    path = get_settings().index_dir / "products.parquet"
    if not path.exists():
        pytest.skip("search index not built")
    import pandas as pd
    return pd.read_parquet(path, columns=["parent_asin", "title", "categories", "category"]).set_index("parent_asin")


def test_rules_alone_agree_with_the_reviewer_on_dev(products):
    """Rule quality is developed on dev rows only; test rows are reported, not tuned on."""
    specs = {q["id"]: q for q in SPECS}
    reviewed = [o for o in OVERRIDES if o["source"].startswith("manual review")]
    dev = [o for o in reviewed if specs[o["query_id"]]["split"] == "dev"]
    rule = [is_relevant(specs[o["query_id"]], products.loc[o["asin"]].to_dict()) for o in dev]
    human = [o["label"] == "relevant" for o in dev]
    n = len(dev)
    agree = sum(r == h for r, h in zip(rule, human)) / n
    pr, ph = sum(rule) / n, sum(human) / n
    pe = pr * ph + (1 - pr) * (1 - ph)
    kappa = (agree - pe) / (1 - pe)
    assert agree >= 0.90 and kappa >= 0.75, (agree, kappa)
