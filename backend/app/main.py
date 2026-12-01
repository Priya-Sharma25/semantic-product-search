"""FastAPI entry point:  uvicorn app.main:app --reload"""
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import BACKEND_DIR, Settings, get_settings
from app.db import database_instance_id, make_sessionmaker
from app.routers import auth, insights, me, search, system
from app.services.search import SearchService

DEFAULT_SECRET = "dev-only-insecure-secret-change-me"


def _load_labels() -> dict[str, dict]:
    """Labeled queries keyed by normalised text, so the compare page can mark relevant results."""
    path = BACKEND_DIR / "eval" / "queries.jsonl"
    if not path.exists():
        return {}
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return {" ".join(r["query"].lower().split()): r for r in rows}


log = logging.getLogger("reviewlens")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.search, app.state.index_error = None, None
        app.state.settings = settings
        app.state.sessionmaker = make_sessionmaker(settings.db_path)
        app.state.instance_id = database_instance_id(app.state.sessionmaker)
        app.state.labels = _load_labels()
        if settings.demo_password and len(settings.demo_password) >= 8:
            from app.seed import ensure_demo_users
            ensure_demo_users(app.state.sessionmaker, settings.demo_password)
        if settings.jwt_secret == DEFAULT_SECRET:
            log.warning("RL_JWT_SECRET is not set; using an insecure development secret.")
        if (settings.index_dir / "meta.json").exists():
            app.state.search = SearchService(settings.index_dir, settings.highlight_threshold)
            log.info("Loaded index %s", settings.index_dir)
        else:
            app.state.index_error = (f"No search index found at {settings.index_dir}. "
                                     "Build it with the pipeline (see README: make index).")
            log.warning(app.state.index_error)
        yield

    app = FastAPI(title="ReviewLens API", version="0.2.0", lifespan=lifespan,
                  description="Semantic product search over Amazon reviews with Word2Vec.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(system.router)
    app.include_router(search.router)
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(insights.router)
    return app


app = create_app()
