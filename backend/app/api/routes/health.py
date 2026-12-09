"""Health check endpoint verifying PostgreSQL/pgvector and Redis connectivity."""

from __future__ import annotations

import redis
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import check_database_health, get_db
from app.schemas.health import DatabaseHealth, HealthResponse

router = APIRouter(tags=["health"])


def _check_redis(redis_url: str) -> bool:
    try:
        client = redis.Redis.from_url(redis_url, socket_connect_timeout=1.5)
        return bool(client.ping())
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse | JSONResponse:
    settings = get_settings()
    try:
        db_status = check_database_health(db)
        db_health = DatabaseHealth(
            connected=bool(db_status["connected"]),
            dialect=str(db_status["dialect"]),
            pgvector=bool(db_status["pgvector"]),
        )
    except Exception:
        payload = HealthResponse(
            status="degraded",
            environment=settings.echo_env,
            database=DatabaseHealth(connected=False, dialect="unknown", pgvector=False),
            redis_connected=False,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    redis_ok = _check_redis(settings.redis_url)
    overall = "ok" if db_health.connected and redis_ok else "degraded"
    return HealthResponse(
        status=overall,
        environment=settings.echo_env,
        database=db_health,
        redis_connected=redis_ok,
    )
