"""Ranking metrics used for evaluation."""
from collections.abc import Sequence


def recall_at_k(ranked: Sequence[str], relevant: set[str] | Sequence[str], k: int = 10) -> float:
    """Share of relevant items that appear in the first k results."""
    rel = set(relevant)
    if not rel:
        raise ValueError("A labeled query needs at least one relevant item.")
    return len(rel & set(ranked[:k])) / len(rel)


def reciprocal_rank(ranked: Sequence[str], relevant: set[str] | Sequence[str], k: int = 10) -> float:
    """1 / rank of the first relevant result within the first k, or 0 if there is none."""
    rel = set(relevant)
    for i, item in enumerate(ranked[:k], start=1):
        if item in rel:
            return 1.0 / i
    return 0.0


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0
