"""Pydantic schemas for health check endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class DatabaseHealth(BaseModel):
    connected: bool
    dialect: str
    pgvector: bool


class HealthResponse(BaseModel):
    status: str
    environment: str
    database: DatabaseHealth
    redis_connected: bool
