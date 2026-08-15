"""Database engine, session factory, and declarative base.

Phase 0 uses synchronous SQLAlchemy. The workload is plain CRUD, and FastAPI runs
sync routes in a threadpool, so nothing blocks the event loop. Phase 1 workers can
adopt async independently.
"""

from __future__ import annotations

from collections.abc import Iterator

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# Postgres is the target, but keeping column types portable lets the test suite run
# on SQLite with no server. JSONB where available, JSON elsewhere.
JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _engine_kwargs(url: str) -> dict:
    if url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {"pool_pre_ping": True}


_settings = get_settings()
engine = sa.create_engine(
    _settings.database_url, future=True, **_engine_kwargs(_settings.database_url)
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a session that rolls back on error."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
