"""Read-only access to the organisation's audit trail."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import Principal, get_current_principal
from app.models import AuditLog
from app.schemas import AuditEntryOut

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


@router.get("", response_model=list[AuditEntryOut])
def list_audit_entries(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
) -> list[AuditLog]:
    """Most recent entries for the caller's organisation.

    The trail is append-only; there is no endpoint to modify or delete entries.
    """
    return list(
        db.execute(
            select(AuditLog)
            .where(AuditLog.organization_id == principal.organization.id)
            .order_by(AuditLog.created_at.desc(), AuditLog.action)
            .limit(min(max(limit, 1), 200))
            .offset(max(offset, 0))
        )
        .scalars()
        .all()
    )
