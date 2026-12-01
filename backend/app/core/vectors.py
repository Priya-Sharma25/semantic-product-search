"""SIF sentence embeddings (Arora, Liang & Ma, 2017) on top of Word2Vec vectors."""
import numpy as np


def sif_weights(kv, a: float = 1e-3) -> np.ndarray:
    """Weight a / (a + p(w)) for every vocabulary word, p(w) = corpus frequency."""
    n = len(kv.index_to_key)
    counts = np.fromiter((kv.get_vecattr(w, "count") for w in kv.index_to_key), dtype=np.float64, count=n)
    p = counts / counts.sum()
    return (a / (a + p)).astype(np.float32)


def weighted_mean(tokens, kv, weights: np.ndarray) -> np.ndarray | None:
    """SIF-weighted average of the known tokens' vectors, or None if no token is known."""
    k2i = kv.key_to_index
    idx = [k2i[t] for t in tokens if t in k2i]
    if not idx:
        return None
    idx = np.asarray(idx)
    return (kv.vectors[idx] * weights[idx, None]).sum(axis=0) / len(idx)


def remove_component(x: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Project out the common direction u (unit vector) from one vector or each row."""
    if x.ndim == 1:
        return x - (x @ u) * u
    return x - np.outer(x @ u, u)


def normalize(x: np.ndarray, eps: float = 1e-9) -> np.ndarray:
    if x.ndim == 1:
        return x / max(float(np.linalg.norm(x)), eps)
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.maximum(norms, eps)


def first_component(x: np.ndarray) -> np.ndarray:
    """First principal direction (no centering, as in SIF)."""
    from sklearn.decomposition import TruncatedSVD

    svd = TruncatedSVD(n_components=1, n_iter=7, random_state=0)
    svd.fit(x)
    u = svd.components_[0].astype(np.float32)
    return u / np.linalg.norm(u)
