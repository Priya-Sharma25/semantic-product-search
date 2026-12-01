"""Password hashing (bcrypt) and access tokens (JWT, HS256)."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def create_token(user_id: int, role: str, secret: str, hours: int, instance_id: str) -> str:
    """`instance_id` ties the token to one database (see app.db.database_instance_id)."""
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "role": role, "iid": instance_id, "iat": now, "exp": now + timedelta(hours=hours)}
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token: str, secret: str) -> dict | None:
    """Payload of a valid, unexpired token, else None."""
    try:
        return jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
