from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import SavedProduct, SearchHistory, User
from app.deps import current_user, get_db, get_search
from app.schemas import HistoryItem, SavedItem
from app.services.search import SearchService

router = APIRouter(prefix="/api/me", tags=["my account"])


@router.get("/history", response_model=list[HistoryItem], summary="My recent searches")
def history(limit: int = Query(50, ge=1, le=200), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SearchHistory).where(SearchHistory.user_id == user.id)
                      .order_by(SearchHistory.created_at.desc(), SearchHistory.id.desc()).limit(limit))
    return [HistoryItem.model_validate(r, from_attributes=True) for r in rows]


@router.delete("/history", status_code=204, summary="Clear my search history")
def clear_history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(SearchHistory).where(SearchHistory.user_id == user.id))
    db.commit()
    return Response(status_code=204)


@router.delete("/history/{item_id}", status_code=204, summary="Delete one search from my history")
def delete_history_item(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(SearchHistory, item_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="That search is not in your history.")
    db.delete(row)
    db.commit()
    return Response(status_code=204)


@router.get("/saved", response_model=list[SavedItem], summary="My saved products")
def saved(user: User = Depends(current_user), db: Session = Depends(get_db), svc: SearchService = Depends(get_search)):
    rows = db.scalars(select(SavedProduct).where(SavedProduct.user_id == user.id).order_by(SavedProduct.created_at.desc()))
    out = []
    for r in rows:
        row = svc.row_of.get(r.asin)
        if row is not None:                       # skip products no longer in the index
            out.append({**svc.product_card(row), "saved_at": r.created_at})
    return out


@router.get("/saved/ids", response_model=list[str], summary="IDs of my saved products")
def saved_ids(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(SavedProduct.asin).where(SavedProduct.user_id == user.id)))


@router.post("/saved/{asin}", status_code=204, summary="Save a product")
def save(asin: str, user: User = Depends(current_user), db: Session = Depends(get_db),
         svc: SearchService = Depends(get_search)):
    if asin not in svc.row_of:
        raise HTTPException(status_code=404, detail=f"No product with id {asin} in the index.")
    exists = db.scalar(select(SavedProduct).where(SavedProduct.user_id == user.id, SavedProduct.asin == asin))
    if not exists:
        db.add(SavedProduct(user_id=user.id, asin=asin))
        db.commit()
    return Response(status_code=204)


@router.delete("/saved/{asin}", status_code=204, summary="Remove a saved product")
def unsave(asin: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(SavedProduct).where(SavedProduct.user_id == user.id, SavedProduct.asin == asin))
    db.commit()
    return Response(status_code=204)
