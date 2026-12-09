"""SQLAlchemy 2 engine, session management, and health check utilities."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health(db: Session) -> dict[str, bool | str]:
    """Verify database connectivity and pgvector availability when on PostgreSQL."""
    db.execute(text("SELECT 1"))
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    pgvector_ready = False
    if dialect == "postgresql":
        row = db.execute(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
        ).scalar()
        pgvector_ready = bool(row)
    return {
        "connected": True,
        "dialect": dialect,
        "pgvector": pgvector_ready,
    }
