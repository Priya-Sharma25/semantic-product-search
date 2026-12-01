"""Request and response models (shown in the OpenAPI docs at /docs)."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config import CATEGORIES


# ---------- requests ----------
class SearchParams(BaseModel):
    """Query-string parameters of GET /api/search."""
    model_config = {"extra": "forbid"}

    q: str = Field(..., min_length=1, max_length=300, description="What the shopper is looking for")
    k: int = Field(10, ge=1, le=50, description="Number of results")
    model: Literal["w2v", "bm25", "sbert"] = Field(
        "w2v", description="w2v = Word2Vec semantic search, bm25 = keyword baseline, sbert = Sentence-BERT (if installed)")
    category: str | None = Field(None, description=f"One of {CATEGORIES}")
    min_rating: float | None = Field(None, ge=0, le=5)
    min_reviews: int | None = Field(None, ge=0, description="Minimum number of ratings on Amazon")
    max_price: float | None = Field(None, gt=0)

    @field_validator("q")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Type a few words to search.")
        return v.strip()

    @field_validator("category")
    @classmethod
    def known_category(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return None
        if v not in CATEGORIES:
            raise ValueError(f"Unknown category '{v}'. Use one of {CATEGORIES}.")
        return v


# ---------- responses ----------


class ProductCard(BaseModel):
    asin: str
    title: str
    category: str
    category_label: str
    store: str | None = None
    price: float | None = None
    rating: float | None = None
    rating_count: int = 0
    image_url: str | None = None


class SearchResult(ProductCard):
    rank: int
    score: float
    snippet: str | None = None
    highlights: list[str] = []


class ExpandedWord(BaseModel):
    word: str
    score: float


class SearchResponse(BaseModel):
    query: str
    model: str
    k: int
    took_ms: float
    candidates: int
    results: list[SearchResult]
    expanded: list[ExpandedWord] = []
    unknown_words: list[str] = []
    fallback: str | None = None
    message: str | None = None


class Review(BaseModel):
    rating: float | None = None
    title: str | None = None
    text: str
    helpful_vote: int = 0
    verified: bool = False
    similarity: float | None = None
    highlights: list[str] = []


class ProductDetail(ProductCard):
    features: str = ""
    description: str = ""
    categories: str = ""
    n_reviews: int = 0
    themes: list[str] = []
    reviews: list[Review] = []


class SimilarProduct(ProductCard):
    score: float


class CategoryStats(BaseModel):
    id: str
    label: str
    products: int
    reviews: int


class Stats(BaseModel):
    products: int
    reviews: int
    vocabulary: int
    vector_size: int
    lite: bool = Field(False, description="True on the small deployment index (fewer products, no Sentence-BERT)")
    categories: list[CategoryStats]
    model: dict
    models_available: list[str]


class Health(BaseModel):
    status: str
    index_loaded: bool
    detail: str | None = None


# ---------- accounts ----------
import re as _re
from datetime import datetime as _dt

_EMAIL_RE = _re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field("", max_length=80)

    @field_validator("email")
    @classmethod
    def valid_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address, like name@example.com.")
        return v


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalise(cls, v: str) -> str:
        return v.strip().lower()


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


def _as_utc(v: _dt) -> _dt:
    """SQLite drops time zones; stored times are UTC, so mark them as such for the browser."""
    from datetime import timezone as _tz
    return v.replace(tzinfo=_tz.utc) if isinstance(v, _dt) and v.tzinfo is None else v


class HistoryItem(BaseModel):
    id: int
    query: str
    model: str
    category: str | None = None
    results: int
    created_at: _dt

    _utc = field_validator("created_at")(classmethod(lambda cls, v: _as_utc(v)))


class SavedItem(ProductCard):
    saved_at: _dt

    _utc = field_validator("saved_at")(classmethod(lambda cls, v: _as_utc(v)))


# ---------- compare ----------
class CompareResult(ProductCard):
    rank: int
    score: float
    relevant: bool | None = None       # set only when the query is in the labeled query set


class CompareColumn(BaseModel):
    model: str
    took_ms: float
    results: list[CompareResult]
    recall_at_10: float | None = None
    reciprocal_rank: float | None = None


class CompareResponse(BaseModel):
    query: str
    labeled_query: str | None = None    # id of the matching labeled query, if any
    split: str | None = None
    relevant_total: int | None = None
    columns: list[CompareColumn]
    overlap: int


# ---------- evaluation ----------
class EvalModelSummary(BaseModel):
    model: str
    recall_at_10: float
    mrr: float
    recall_ceiling: float | None = None
    queries: int
    median_ms: float | None = None


class EvalSummary(BaseModel):
    split: str
    created: str | None = None
    label_version: str | None = None
    index: str | None = None
    models: list[EvalModelSummary]
    by_category: dict[str, dict[str, dict[str, float]]]
    by_style: dict[str, dict[str, dict[str, float]]]
    recall_curve: dict[str, list[float]]
    experiments: list[dict]


class EvalQueryRow(BaseModel):
    id: str
    query: str
    category: str | None = None
    style: str | None = None
    model: str
    recall_at_10: float
    reciprocal_rank: float
    first_hit: int | None = None


# ---------- embeddings ----------
class Neighbour(BaseModel):
    word: str
    score: float


class NeighboursOut(BaseModel):
    word: str
    neighbours: list[Neighbour]


class AnalogyOut(BaseModel):
    positive: list[str]
    negative: list[str]
    results: list[Neighbour]


class ProjectionPoint(BaseModel):
    word: str
    x: float
    y: float
    group: str


class EmbeddingInfo(BaseModel):
    model: dict
    vocabulary: int
    vector_size: int
    part_weights: dict | None = None
