"""Audit trail helper.

Every state change and authentication event writes a row here. The caller is
responsible for committing — the audit row participates in the same transaction as
the change it describes, so the two cannot diverge.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog


class AuditAction:
    ORGANIZATION_CREATED = "organization.created"
    USER_REGISTERED = "user.registered"
    LOGIN_SUCCEEDED = "auth.login_succeeded"
    LOGIN_FAILED = "auth.login_failed"
    LOGOUT = "auth.logout"
    CASE_CREATED = "case.created"
    CASE_STATUS_CHANGED = "case.status_changed"
    DOCUMENT_UPLOADED = "document.uploaded"
    DOCUMENT_DUPLICATE_REJECTED = "document.duplicate_rejected"
    DOCUMENT_DOWNLOADED = "document.downloaded"
    DOCUMENT_INTEGRITY_FAILED = "document.integrity_failed"


def record(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    request: Request | None = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        before=before,
        after=after,
        ip_address=_client_ip(request),
        user_agent=(request.headers.get("user-agent")[:400] if request else None),
    )
    db.add(entry)
    return entry


def _client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    # Behind the Next.js proxy the real client address arrives in X-Forwarded-For.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return request.client.host[:64] if request.client else None
