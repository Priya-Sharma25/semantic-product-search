"""Optional Sentence-BERT model (contextual embeddings), the project's stretch-goal comparison.

It is active only when both are true:
  * the index folder has sbert_vecs.npy (built by `python -m pipeline.build_sbert`), and
  * the sentence-transformers package is installed (backend/requirements-sbert.txt).
Otherwise search simply offers Word2Vec and BM25.
"""
import json
import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("reviewlens")
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def product_text(title: str, reviews: list[str], max_chars: int = 900) -> str:
    """What SBERT reads for a product: the title, then the most helpful reviews, cut to ~256 tokens."""
    text = (title or "").strip()
    for r in reviews:
        if len(text) >= max_chars:
            break
        text += " | " + (r or "").strip()
    return text[:max_chars]


class SbertIndex:
    def __init__(self, index_dir: Path):
        from sentence_transformers import SentenceTransformer   # optional dependency

        meta = json.loads((index_dir / "sbert.json").read_text())
        self.model_name = meta.get("model", MODEL_NAME)
        self.model = SentenceTransformer(self.model_name, device="cpu")
        self.matrix = np.load(index_dir / "sbert_vecs.npy").astype(np.float32)

    def encode(self, text: str) -> np.ndarray:
        return self.model.encode([text], normalize_embeddings=True, convert_to_numpy=True)[0].astype(np.float32)


def load_optional(index_dir: Path) -> SbertIndex | None:
    if not (index_dir / "sbert_vecs.npy").exists():
        return None
    try:
        idx = SbertIndex(index_dir)
        log.info("Sentence-BERT model loaded (%s)", idx.model_name)
        return idx
    except ImportError:
        log.info("sbert_vecs.npy found but sentence-transformers is not installed; SBERT disabled.")
    except Exception as e:  # a missing model download etc. must not stop the app
        log.warning("Could not load Sentence-BERT (%s); SBERT disabled.", e)
    return None
