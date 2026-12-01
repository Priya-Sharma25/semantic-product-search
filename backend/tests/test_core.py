import numpy as np
import pytest

from app.core.bm25 import bm25_matrix, bm25_scores
from app.core.metrics import mean, recall_at_k, reciprocal_rank
from app.core.text import split_sentences, tokenize
from app.core.vectors import normalize, remove_component


def test_tokenize_keeps_negation_and_strips_markup():
    toks = tokenize("Doesn't leave a WHITE cast!!<br/>See https://amzn.to/x &amp; more")
    assert toks == ["doesn't", "leave", "a", "white", "cast", "see", "more"]


def test_strip_markup_removes_amazon_video_ids():
    from app.core.text import strip_markup
    assert strip_markup("[[VIDEOID:ac33301df9d]] Great washer") == "Great washer"


def test_tokenize_curly_apostrophe():
    assert tokenize("won’t dry") == ["won't", "dry"]


def test_split_sentences_filters_short_and_long():
    text = "Great. This cleanser is very gentle on my skin! " + "word " * 50
    assert split_sentences(text) == ["This cleanser is very gentle on my skin!"]


def test_metrics_match_the_worked_example_in_the_slides():
    runs = [
        (["a", "x", "y", "c"] + ["z"] * 6, {"a", "b", "c", "d"}),   # recall 2/4, first hit at rank 1
        (["x", "y", "f", "z", "w", "v", "e"], {"e", "f"}),          # recall 2/2, first hit at rank 3
        (["x"] * 10, {"g", "h", "i"}),                               # nothing found
    ]
    recalls = [recall_at_k(r, rel) for r, rel in runs]
    rrs = [reciprocal_rank(r, rel) for r, rel in runs]
    assert recalls == [0.5, 1.0, 0.0]
    assert rrs == [1.0, pytest.approx(1 / 3), 0.0]
    assert mean(recalls) == pytest.approx(0.5)
    assert mean(rrs) == pytest.approx(0.444, abs=1e-3)


def test_reciprocal_rank_ignores_hits_after_k():
    assert reciprocal_rank(["x"] * 10 + ["a"], {"a"}, k=10) == 0.0


def test_recall_requires_labels():
    with pytest.raises(ValueError):
        recall_at_k(["a"], set())


def test_bm25_prefers_documents_with_the_term():
    # doc0: "quiet quiet dishwasher", doc1: "dishwasher", doc2: "kettle"   vocab: quiet=0, dishwasher=1, kettle=2
    m = bm25_matrix(indptr=[0, 2, 3, 4], indices=[0, 1, 1, 2], tf=[2, 1, 1, 1], n_terms=3)
    s = bm25_scores(m, [0, 1])
    assert s[0] > s[1] > s[2] == 0


def test_remove_component_and_normalize():
    u = np.array([1.0, 0.0])
    x = remove_component(np.array([[3.0, 4.0]]), u)
    assert np.allclose(x, [[0.0, 4.0]])
    assert np.allclose(np.linalg.norm(normalize(np.array([[3.0, 4.0]])), axis=1), 1.0)
