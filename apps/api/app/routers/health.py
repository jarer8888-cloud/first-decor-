"""Liveness and readiness probes."""

from __future__ import annotations

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas import ReadinessOut
from app.storage import get_storage

router = APIRouter(tags=["health"])


@router.get("/health")
def liveness() -> dict[str, str]:
    """Process liveness only — deliberately checks no dependency."""
    return {"status": "ok", "phase": "0"}


@router.get("/health/ready", response_model=ReadinessOut)
def readiness(response: Response, db: Session = Depends(get_db)) -> ReadinessOut:
    settings = get_settings()

    try:
        db.execute(sa.text("SELECT 1"))
        database = "ok"
    except Exception as exc:  # noqa: BLE001 - probe reports, never raises
        database = f"error: {type(exc).__name__}"

    # Redis has no Phase 0 consumer; it is provisioned for the Phase 1 queue. Report
    # its state without letting it fail readiness.
    try:
        import redis

        redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1).ping()
        redis_status = "ok"
    except Exception as exc:  # noqa: BLE001
        redis_status = f"unavailable: {type(exc).__name__}"

    try:
        backend = get_storage()
        storage_status = "ok" if backend.healthy() else "error"
        backend_name = backend.name
    except Exception as exc:  # noqa: BLE001
        storage_status = f"error: {type(exc).__name__}"
        backend_name = settings.storage_backend

    ready = database == "ok" and storage_status == "ok"
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessOut(
        status="ready" if ready else "not_ready",
        database=database,
        redis=redis_status,
        storage=storage_status,
        storage_backend=backend_name,
    )
