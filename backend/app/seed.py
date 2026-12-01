"""Create the two demo accounts used in the demo and viva:

    shopper@reviewlens.demo   (role: shopper)
    analyst@reviewlens.demo   (role: analyst — can re-run the evaluation)

Both use the password in RL_DEMO_PASSWORD (backend/.env). Re-running resets their passwords.

    python -m app.seed
"""
from sqlalchemy import select

from app.config import get_settings
from app.core.security import hash_password
from app.db import User, make_sessionmaker

DEMO_USERS = [("shopper@reviewlens.demo", "Demo Shopper", "shopper"), ("analyst@reviewlens.demo", "Demo Analyst", "analyst")]


def ensure_demo_users(Session, password: str) -> None:
    with Session() as db:
        for email, name, role in DEMO_USERS:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                db.add(User(email=email, name=name, role=role, password_hash=hash_password(password)))
            else:
                user.role, user.password_hash = role, hash_password(password)
        db.commit()


def main() -> None:
    s = get_settings()
    if not s.demo_password or len(s.demo_password) < 8:
        raise SystemExit("Set RL_DEMO_PASSWORD (at least 8 characters) in backend/.env first.")
    ensure_demo_users(make_sessionmaker(s.db_path), s.demo_password)
    print(f"Demo accounts ready in {s.db_path}: " + ", ".join(e for e, _, _ in DEMO_USERS))


if __name__ == "__main__":
    main()
