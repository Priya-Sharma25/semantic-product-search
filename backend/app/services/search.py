"""In-memory search over a built index (see pipeline/build_index.py)."""
import json
import math
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
from gensim.models import KeyedVectors
from gensim.models.phrases import FrozenPhrases
from scipy import sparse

from app.config import CATEGORY_LABELS
from app.core.bm25 import bm25_scores
from app.core.text import strip_markup, tokenize
from app.core.vectors import normalize, remove_component, sif_weights, weighted_mean

MODELS = ("w2v", "bm25", "sbert")
INFORMATIVE_WEIGHT = 0.5   # SIF weight below this = very common word, never highlighted
EXPANSION_VOCAB = 25000    # "understood as" only shows the most frequent words, which filters out typos


def _clean(value):
    """Make pandas/numpy values JSON-friendly."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, np.generic):
        value = value.item()
        return None if isinstance(value, float) and math.isnan(value) else value
    return value


class SearchService:
    def __init__(self, index_dir: Path, highlight_threshold: float = 0.55):
        self.index_dir = Path(index_dir)
        self.meta = json.loads((self.index_dir / "meta.json").read_text())
        self.kv = KeyedVectors.load(str(self.index_dir / "vectors.kv"), mmap="r")
        self.phraser = FrozenPhrases.load(str(self.index_dir / "phrases.pkl"))
        self.weights = sif_weights(self.kv, self.meta.get("sif_a", 1e-3))
        self.pc = np.load(self.index_dir / "pc.npy")
        self.matrix = np.load(self.index_dir / "product_vecs.npy")
        # Long text (features, description) stays on disk and is read per product page: it would
        # otherwise take ~100 MB of RAM, too much for a 512 MB deployment.
        self.products = pd.read_parquet(self.index_dir / "products.parquet",
                                        columns=["parent_asin", "category", "title", "store", "price", "average_rating",
                                                 "rating_number", "n_reviews", "image_url", "categories"])
        self.row_of = {a: i for i, a in enumerate(self.products["parent_asin"])}
        self.rating = self.products["average_rating"].fillna(0).to_numpy(np.float32)
        self.n_ratings = self.products["rating_number"].fillna(0).to_numpy(np.float32)
        self.price = self.products["price"].astype(float).to_numpy(np.float32)
        self.category = self.products["category"].to_numpy()
        self.highlight_threshold = highlight_threshold
        self.bm25 = None
        if (self.index_dir / "bm25.npz").exists():
            self.bm25 = sparse.load_npz(self.index_dir / "bm25.npz").tocsc()
            self.bm25_vocab = json.loads((self.index_dir / "bm25_vocab.json").read_text())
        self._suggest_words = [w for w in self.kv.index_to_key[:60000] if w.isalpha() or "_" in w]
        self._db = self.index_dir / "reviews.sqlite"
        from app.services.sbert import load_optional   # optional Sentence-BERT comparison model
        self.sbert = load_optional(self.index_dir)

    # ---------- helpers ----------
    def _sql(self, query: str, args=()) -> list[tuple]:
        con = sqlite3.connect(f"file:{self._db}?mode=ro", uri=True)
        try:
            return con.execute(query, args).fetchall()
        finally:
            con.close()

    def analyze(self, text: str) -> tuple[list[str], list[str]]:
        raw = tokenize(text)
        return raw, list(self.phraser[raw])

    def _vector(self, tokens: list[str]):
        """Returns (raw SIF vector normalized, index-space vector) or (None, None)."""
        v = weighted_mean(tokens, self.kv, self.weights)
        if v is None:
            return None, None
        return normalize(v), normalize(remove_component(v, self.pc)).astype(np.float32)

    def _mask(self, category=None, min_rating=None, min_reviews=None, max_price=None) -> np.ndarray:
        mask = np.ones(len(self.products), dtype=bool)
        if category:
            mask &= self.category == category
        if min_rating:
            mask &= self.rating >= min_rating
        if min_reviews:
            mask &= self.n_ratings >= min_reviews
        if max_price:
            mask &= self.price <= max_price  # NaN prices are excluded when a price limit is set
        return mask

    def product_card(self, row: int) -> dict:
        p = self.products.iloc[row]
        return {
            "asin": p["parent_asin"], "title": p["title"], "category": p["category"],
            "category_label": CATEGORY_LABELS.get(p["category"], p["category"]),
            "store": _clean(p["store"]) or None, "price": _clean(p["price"]),
            "rating": _clean(p["average_rating"]), "rating_count": int(_clean(p["rating_number"]) or 0),
            "image_url": _clean(p["image_url"]),
        }

    def _informative(self, token: str) -> bool:
        """True for words that carry meaning; very frequent words ("the", "for", "but") get low SIF weight."""
        i = self.kv.key_to_index.get(token)
        return i is not None and self.weights[i] >= INFORMATIVE_WEIGHT

    def _highlights(self, sentence_tokens: list[str], query_tokens: list[str]) -> list[str]:
        known_q = [q for q in query_tokens if self._informative(q)]
        out = []
        for t in dict.fromkeys(sentence_tokens):
            if not self._informative(t):
                continue
            if t in query_tokens:
                out.append(t)
            elif known_q and t in self.kv.key_to_index and len(t) > 2:
                if max(float(self.kv.similarity(t, q)) for q in known_q) >= self.highlight_threshold:
                    out.append(t)
        return [w.replace("_", " ") for w in out]

    def _best_snippets(self, rows: list[int], qvec_raw, query_tokens: list[str]) -> dict[int, dict]:
        if not rows:
            return {}
        placeholders = ",".join("?" * len(rows))
        by_row: dict[int, list[str]] = {}
        for r, text in self._sql(f"SELECT product_row, text FROM sentences WHERE product_row IN ({placeholders})", rows):
            by_row.setdefault(r, []).append(text)
        out = {}
        for r, sentences in by_row.items():
            best, best_score, best_tokens = None, -2.0, []
            for s in sentences:
                raw, phrased = self.analyze(s)
                if qvec_raw is not None:
                    v = weighted_mean(phrased, self.kv, self.weights)
                    score = -1.0 if v is None else float(normalize(v) @ qvec_raw)
                else:
                    score = float(len(set(raw) & set(query_tokens)))
                if score > best_score:
                    best, best_score, best_tokens = s, score, phrased + raw
            if best:
                best = strip_markup(best)
                out[r] = {"snippet": best, "highlights": self._highlights(best_tokens, query_tokens)}
        return out

    # ---------- public API ----------
    def search(self, query: str, k: int = 10, model: str = "w2v", category: str | None = None,
               min_rating: float | None = None, min_reviews: int | None = None, max_price: float | None = None,
               with_snippets: bool = True) -> dict:
        t0 = time.perf_counter()
        raw, phrased = self.analyze(query)
        unknown = [t for t in phrased if t not in self.kv.key_to_index]
        mask = self._mask(category, min_rating, min_reviews, max_price)
        fallback, message, expanded, qvec_raw = None, None, [], None

        scores = None
        if model == "w2v":
            qvec_raw, qvec = self._vector(phrased)
            if qvec is not None:
                scores = self.matrix @ qvec
                expanded = [{"word": w.replace("_", " "), "score": round(float(s), 3)}
                            for w, s in self.kv.similar_by_vector(qvec_raw, topn=40)
                            if w not in phrased and w not in raw
                            and self.kv.key_to_index[w] < EXPANSION_VOCAB][:6]
            elif self.bm25 is not None:
                model, fallback = "bm25", "None of the query words are in the model's vocabulary, so keyword search (BM25) was used."
            else:
                message = "None of the query words are in the model's vocabulary. Try different words."
        if model == "sbert":
            if self.sbert is None:
                message = "Sentence-BERT is not available on this server. Use Word2Vec or BM25."
            else:
                scores = self.sbert.matrix @ self.sbert.encode(query)
                qvec_raw, _ = self._vector(phrased)   # Word2Vec still picks and highlights the snippet
        if model == "bm25" and self.bm25 is None:
            message = "The keyword (BM25) index is not available."
        elif model == "bm25":
            ids = [self.bm25_vocab[t] for t in raw if t in self.bm25_vocab]
            scores = bm25_scores(self.bm25, ids)
            if not ids:
                message = "None of the query words appear in any product."
                scores = None

        results = []
        candidates = int(mask.sum())
        if scores is not None:
            scores = np.where(mask, scores, -np.inf)
            k_eff = min(k, candidates)
            if k_eff > 0:
                top = np.argpartition(-scores, k_eff - 1)[:k_eff]
                top = top[np.argsort(-scores[top], kind="stable")]
                top = [int(i) for i in top if np.isfinite(scores[i]) and (model != "bm25" or scores[i] > 0)]
                snippets = self._best_snippets(top, qvec_raw, raw + phrased) if with_snippets else {}
                for rank, row in enumerate(top, start=1):
                    results.append({"rank": rank, "score": round(float(scores[row]), 4), **self.product_card(row),
                                    **snippets.get(row, {"snippet": None, "highlights": []})})
        return {"query": query, "model": model, "k": k, "took_ms": round((time.perf_counter() - t0) * 1000, 1),
                "candidates": candidates, "results": results, "expanded": expanded,
                "unknown_words": [u.replace("_", " ") for u in unknown], "fallback": fallback, "message": message}

    def _details(self, asin: str) -> dict:
        import pyarrow.parquet as pq
        t = pq.read_table(self.index_dir / "products.parquet", columns=["features", "description"],
                          filters=[("parent_asin", "=", asin)])
        rows = t.to_pylist()
        return rows[0] if rows else {}

    def product(self, asin: str, query: str | None = None, n_reviews: int = 5) -> dict | None:
        row = self.row_of.get(asin)
        if row is None:
            return None
        p = self.products.iloc[row]
        reviews = [{"rating": r[0], "title": strip_markup(r[1]), "text": strip_markup(r[2]), "helpful_vote": r[3], "verified": bool(r[4])}
                   for r in self._sql("SELECT rating, title, text, helpful_vote, verified FROM reviews "
                                      "WHERE product_row = ? ORDER BY helpful_vote DESC", (row,))]
        q_tokens: list[str] = []
        if query:
            raw, phrased = self.analyze(query)
            q_tokens = raw + phrased
            qvec_raw, _ = self._vector(phrased)
            if qvec_raw is not None:
                for r in reviews:
                    v = weighted_mean(self.analyze(f"{r['title']}. {r['text']}")[1], self.kv, self.weights)
                    r["similarity"] = None if v is None else round(float(normalize(v) @ qvec_raw), 3)
                reviews.sort(key=lambda r: r.get("similarity") or -1, reverse=True)
        for r in reviews:
            if q_tokens:
                raw, phrased = self.analyze(r["text"])
                r["highlights"] = self._highlights(phrased + raw, q_tokens)
            else:
                r["highlights"] = []
        themes = [w.replace("_", " ") for w, _ in self.kv.similar_by_vector(self.matrix[row], topn=10)
                  if w.isalpha() or "_" in w][:6]
        details = self._details(asin)
        return {**self.product_card(row), "features": details.get("features") or "",
                "description": details.get("description") or "", "categories": _clean(p["categories"]) or "",
                "n_reviews": int(_clean(p["n_reviews"]) or 0), "themes": themes, "reviews": reviews[:n_reviews]}

    def similar(self, asin: str, k: int = 8) -> list[dict] | None:
        row = self.row_of.get(asin)
        if row is None:
            return None
        k = min(k, len(self.products) - 1)
        if k <= 0:
            return []
        scores = self.matrix @ self.matrix[row]
        scores[row] = -np.inf
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        return [{"score": round(float(scores[i]), 4), **self.product_card(int(i))} for i in top]

    def suggest(self, prefix: str, limit: int = 8) -> list[str]:
        p = prefix.strip().lower().replace(" ", "_")
        if len(p) < 2:
            return []
        out = []
        for w in self._suggest_words:
            if w.startswith(p):
                out.append(w.replace("_", " "))
                if len(out) >= limit:
                    break
        return out

    def stats(self) -> dict:
        by_cat = self.products.groupby("category").agg(products=("parent_asin", "size"), reviews=("n_reviews", "sum"))
        return {
            "products": int(len(self.products)), "reviews": int(self.products["n_reviews"].sum()),
            "vocabulary": len(self.kv.index_to_key), "vector_size": int(self.kv.vector_size),
            "categories": [{"id": c, "label": CATEGORY_LABELS.get(c, c), "products": int(r.products),
                            "reviews": int(r.reviews)} for c, r in by_cat.iterrows()],
            "lite": bool(self.meta.get("lite", False)),
            "model": self.meta.get("model_params", {}), "models_available": ["w2v"] + (["bm25"] if self.bm25 is not None else [])
                                + (["sbert"] if self.sbert is not None else []),
        }


# ---------------------------------------------------------------- embedding explorer
# Seed words per category for the 2-D word map; each seed is shown with its nearest neighbours.
MAP_SEEDS = {
    "All Beauty": ["moisturizer", "lipstick", "frizz", "mascara", "sunscreen", "fragrance"],
    "Appliances": ["dishwasher", "refrigerator", "dryer", "ice_maker", "filter", "thermostat"],
    "Video Games": ["controller", "headset", "multiplayer", "gameplay", "joystick", "graphics"],
}


def _key(word: str) -> str:
    return word.strip().lower().replace(" ", "_")


def neighbours(service: "SearchService", word: str, k: int = 10) -> list[dict] | None:
    w = _key(word)
    if w not in service.kv.key_to_index:
        return None
    return [{"word": x.replace("_", " "), "score": round(float(s), 3)} for x, s in service.kv.most_similar(w, topn=k)]


def analogy(service: "SearchService", positive: list[str], negative: list[str], k: int = 5) -> list[dict] | None:
    pos, neg = [_key(w) for w in positive], [_key(w) for w in negative]
    if not pos or any(w not in service.kv.key_to_index for w in pos + neg):
        return None
    return [{"word": x.replace("_", " "), "score": round(float(s), 3)}
            for x, s in service.kv.most_similar(positive=pos, negative=neg, topn=k)]


def projection(service: "SearchService", per_seed: int = 7) -> list[dict]:
    """2-D t-SNE map of seed words and their neighbours, computed once and cached."""
    cached = getattr(service, "_projection", None)
    if cached is not None:
        return cached
    stored = service.index_dir / "projection.json"     # precomputed for deployments (pipeline.build_lite)
    if stored.exists():
        service._projection = json.loads(stored.read_text())
        return service._projection
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE

    words, groups = [], []
    for group, seeds in MAP_SEEDS.items():
        for seed in seeds:
            if seed not in service.kv.key_to_index:
                continue
            for w in [seed] + [x for x, _ in service.kv.most_similar(seed, topn=per_seed)]:
                if w not in words:
                    words.append(w)
                    groups.append(group)
    if len(words) < 3:
        service._projection = []
        return service._projection
    vecs = np.asarray([service.kv.get_vector(w, norm=True) for w in words])
    reduced = PCA(n_components=min(30, len(words) - 1, vecs.shape[1]), random_state=0).fit_transform(vecs)
    if len(words) >= 20:   # t-SNE keeps neighbourhoods readable; tiny vocabularies just use PCA
        xy = TSNE(n_components=2, perplexity=min(15, len(words) // 4), random_state=0, init="pca").fit_transform(reduced)
    else:
        xy = reduced[:, :2]
    xy = (xy - xy.min(0)) / np.maximum(xy.max(0) - xy.min(0), 1e-9)
    service._projection = [{"word": w.replace("_", " "), "x": round(float(x), 4), "y": round(float(y), 4), "group": g}
                           for w, (x, y), g in zip(words, xy, groups)]
    return service._projection
