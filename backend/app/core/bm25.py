"""BM25 keyword baseline as a precomputed sparse matrix.

Each cell holds the BM25 contribution of one term to one document, so scoring a
query is just summing the columns of its terms.
"""
import numpy as np
from scipy import sparse


def bm25_matrix(indptr, indices, tf, n_terms: int, k1: float = 1.2, b: float = 0.75) -> sparse.csc_matrix:
    indptr = np.asarray(indptr, dtype=np.int64)
    indices = np.asarray(indices, dtype=np.int32)
    tf = np.asarray(tf, dtype=np.float32)
    n_docs = len(indptr) - 1
    cumulative = np.concatenate([[0.0], np.cumsum(tf, dtype=np.float64)])
    dl = (cumulative[indptr[1:]] - cumulative[indptr[:-1]]).astype(np.float32)  # document lengths
    avgdl = max(float(dl.mean()), 1e-9) if n_docs else 1.0
    df = np.bincount(indices, minlength=n_terms)
    idf = np.log1p((n_docs - df + 0.5) / (df + 0.5)).astype(np.float32)
    rows = np.repeat(np.arange(n_docs), np.diff(indptr))
    denom = tf + k1 * (1 - b + b * dl[rows] / avgdl)
    data = idf[indices] * tf * (k1 + 1) / denom
    return sparse.csr_matrix((data.astype(np.float32), indices, indptr), shape=(n_docs, n_terms)).tocsc()


def bm25_scores(matrix: sparse.csc_matrix, term_ids: list[int]) -> np.ndarray:
    if not term_ids:
        return np.zeros(matrix.shape[0], dtype=np.float32)
    return np.asarray(matrix[:, term_ids].sum(axis=1)).ravel()
