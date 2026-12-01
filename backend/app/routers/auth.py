from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_token, hash_password, verify_password
from app.db import User
from app.deps import current_user, get_db
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(prefix="/api/auth", tags=["accounts"])


def _token(request: Request, user: User) -> dict:
    s = request.app.state.settings
    return {"access_token": create_token(user.id, user.role, s.jwt_secret, s.jwt_expire_hours,
                                         request.app.state.instance_id),
            "token_type": "bearer", "user": UserOut.model_validate(user, from_attributes=True)}


@router.post("/register", response_model=TokenOut, status_code=201, summary="Create a shopper account")
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(status_code=409, detail="That email already has an account. Sign in instead.")
    user = User(email=body.email, name=body.name.strip(), password_hash=hash_password(body.password), role="shopper")
    db.add(user)
    db.commit()
    return _token(request, user)


@router.post("/login", response_model=TokenOut, summary="Sign in and get an access token")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    return _token(request, user)


@router.get("/me", response_model=UserOut, summary="The signed-in user")
def me(user: User = Depends(current_user)):
    return UserOut.model_validate(user, from_attributes=True)
