"""FastAPI dependencies: search service, database session and the signed-in user."""
from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db import User
from app.services.search import SearchService

_bearer = HTTPBearer(auto_error=False)


def get_search(request: Request) -> SearchService:
    service = getattr(request.app.state, "search", None)
    if service is None:
        raise HTTPException(status_code=503, detail=request.app.state.index_error or "Search index is not loaded.")
    return service


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.sessionmaker() as session:
        yield session


def optional_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                  db: Session = Depends(get_db)) -> User | None:
    """The signed-in user, or None for guests. An invalid token is treated as a guest, and so is a token
    issued by an earlier copy of the database (its user id may now belong to someone else)."""
    if creds is None:
        return None
    payload = decode_token(creds.credentials, request.app.state.settings.jwt_secret)
    if not payload or payload.get("iid") != request.app.state.instance_id:
        return None
    return db.get(User, int(payload["sub"]))


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to use this feature.",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require_analyst(user: User = Depends(current_user)) -> User:
    if user.role != "analyst":
        raise HTTPException(status_code=403, detail="Only analyst accounts can run the evaluation.")
    return user
