from fastapi import APIRouter, Depends, Request

from app.deps import get_search
from app.schemas import Health, Stats
from app.services.search import SearchService

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=Health, summary="Liveness and index status")
def health(request: Request):
    loaded = getattr(request.app.state, "search", None) is not None
    return {"status": "ok", "index_loaded": loaded, "detail": None if loaded else request.app.state.index_error}


@router.get("/stats", response_model=Stats, summary="Index size and model settings")
def stats(svc: SearchService = Depends(get_search)):
    return svc.stats()
