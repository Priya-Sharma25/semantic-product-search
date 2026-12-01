from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SearchHistory, User
from app.deps import get_db, get_search, optional_user
from app.schemas import ProductDetail, SearchParams, SearchResponse, SimilarProduct
from app.services.search import SearchService

router = APIRouter(prefix="/api", tags=["search"])

# The same search arriving again within this window is one search, not two: React runs page effects twice
# in development, and a page refresh or double click repeats the request.
DUPLICATE_WINDOW = timedelta(seconds=10)


def _record_search(db: Session, user: User, params: SearchParams, model: str, n_results: int) -> None:
    last = db.scalar(select(SearchHistory).where(SearchHistory.user_id == user.id)
                     .order_by(SearchHistory.id.desc()).limit(1))
    if last is not None and (last.query, last.model, last.category) == (params.q, model, params.category):
        created = last.created_at if last.created_at.tzinfo else last.created_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - created < DUPLICATE_WINDOW:
            return
    db.add(SearchHistory(user_id=user.id, query=params.q, model=model, category=params.category, results=n_results))
    db.commit()


@router.get("/search", response_model=SearchResponse, summary="Top-K product search")
def search(params: Annotated[SearchParams, Query()], svc: SearchService = Depends(get_search),
           user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    res = svc.search(params.q, k=params.k, model=params.model, category=params.category,
                     min_rating=params.min_rating, min_reviews=params.min_reviews, max_price=params.max_price)
    if user is not None:   # signed-in searches are kept in the user's history; guests leave no record
        _record_search(db, user, params, res["model"], len(res["results"]))
    return res


@router.get("/suggest", response_model=list[str], summary="Autocomplete from the model vocabulary")
def suggest(prefix: str = Query(..., min_length=1, max_length=60), svc: SearchService = Depends(get_search)):
    return svc.suggest(prefix)


@router.get("/products/{asin}", response_model=ProductDetail, summary="Product details and closest reviews")
def product(asin: str, q: str | None = Query(None, max_length=300), svc: SearchService = Depends(get_search)):
    item = svc.product(asin, query=q)
    if item is None:
        raise HTTPException(status_code=404, detail=f"No product with id {asin} in the index.")
    return item


@router.get("/products/{asin}/similar", response_model=list[SimilarProduct], summary="Nearest products")
def similar(asin: str, k: int = Query(8, ge=1, le=24), svc: SearchService = Depends(get_search)):
    items = svc.similar(asin, k=k)
    if items is None:
        raise HTTPException(status_code=404, detail=f"No product with id {asin} in the index.")
    return items
