from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import BACKEND_DIR, settings


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for Sentinel ORM models."""


def _ensure_sqlite_dir() -> None:
    """Create the parent directory for SQLite database files if needed."""
    if settings.DATABASE_URL.startswith("sqlite"):
        storage_dir = BACKEND_DIR / "storage"
        storage_dir.mkdir(parents=True, exist_ok=True)
        (storage_dir / "snapshots").mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir()

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def init_db() -> None:
    """Create all database tables if they do not exist."""
    import app.models  # noqa: F401 - ensure models are registered on Base.metadata

    _ensure_sqlite_dir()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session for FastAPI dependencies."""
    async with AsyncSessionLocal() as session:
        yield session

