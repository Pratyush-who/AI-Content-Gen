"""Cross-dialect column types for PostgreSQL (JSONB, pgvector) and SQLite tests."""

from __future__ import annotations

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB


def jsonb_type():
    """PostgreSQL JSONB with SQLite JSON fallback for unit tests."""
    return JSONB().with_variant(JSON(), "sqlite")


def vector_type(dimensions: int = 1536):
    """pgvector VECTOR(dim) with SQLite JSON fallback for unit tests."""
    return Vector(dimensions).with_variant(JSON(), "sqlite")
