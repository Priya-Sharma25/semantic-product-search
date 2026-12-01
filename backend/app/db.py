"""SQLite storage for accounts, search history and saved products (SQLAlchemy 2.0)."""
import secrets
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class AppMeta(Base):
    """Key-value facts about this database. `instance_id` is random and created with the database."""
    __tablename__ = "app_meta"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80), default="")
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default="shopper")   # shopper | analyst
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SearchHistory(Base):
    __tablename__ = "search_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    query: Mapped[str] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(10))
    category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    results: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class SavedProduct(Base):
    __tablename__ = "saved_products"
    __table_args__ = (UniqueConstraint("user_id", "asin"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    asin: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def make_sessionmaker(db_path: Path) -> sessionmaker:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


def database_instance_id(Session: sessionmaker) -> str:
    """A random ID stored in the database the first time it is opened.

    Login tokens carry it, so a token issued before the database was recreated (Render's free disk is
    wiped on every restart) is rejected instead of matching whichever new user received the same id."""
    with Session() as db:
        row = db.scalar(select(AppMeta).where(AppMeta.key == "instance_id"))
        if row is None:
            row = AppMeta(key="instance_id", value=secrets.token_hex(16))
            db.add(row)
            db.commit()
        return row.value
