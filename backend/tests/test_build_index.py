import numpy as np

from app.core.text import tokenize
from app.core.vectors import weighted_mean
from pipeline import build_index as bi


def test_part_weights_reproduce_the_old_concatenated_mean(settings):
    model = settings.models_dir / "tiny"
    title, meta, reviews = "quiet dishwasher", "compact dishwasher for small apartment", "silent dishwasher in my studio"

    bi._init_worker(str(model), 1e-3, (2, 1, 1))
    vec, counts = bi._embed_doc((title, meta, reviews, f"{title} {title} {meta} {reviews}"))
    old = weighted_mean(list(bi._W["phraser"][tokenize(f"{title} {title} {meta} {reviews}")]), bi._W["kv"], bi._W["weights"])
    assert np.allclose(vec, old, atol=1e-5)
    assert counts["dishwasher"] == 4          # BM25 document is unchanged: title twice + meta + reviews

    bi._init_worker(str(model), 1e-3, (1, 0, 0))
    title_only, _ = bi._embed_doc((title, meta, reviews, title))
    expected = weighted_mean(list(bi._W["phraser"][tokenize(title)]), bi._W["kv"], bi._W["weights"])
    assert np.allclose(title_only, expected, atol=1e-5)


def test_zero_weight_parts_fall_back_instead_of_dropping_the_product(settings):
    bi._init_worker(str(settings.models_dir / "tiny"), 1e-3, (1, 0, 0))
    vec, _ = bi._embed_doc(("", "compact dishwasher", "", "compact dishwasher"))   # no title words at all
    assert vec is not None and np.isfinite(vec).all()
