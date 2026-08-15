"""Request dependencies: authentication and organisation scoping.

Every case/document route resolves a ``Principal``, which carries the organisation the
caller is acting within. Queries must filter by ``principal.organization.id`` — a
cross-organisation read returns 404, never 403, so existence is not disclosed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import MemberRole, Membership, Organization, User
from app.security import decode_access_token

WRITE_ROLES = (MemberRole.owner, MemberRole.analyst)


@dataclass(frozen=True)
class Principal:
    user: User
    membership: Membership
    organization: Organization

    @property
    def role(self) -> MemberRole:
        return self.membership.role

    @property
    def can_write(self) -> bool:
        return self.role in WRITE_ROLES


_UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
)


def get_current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    token = request.cookies.get(get_settings().session_cookie_name)
    if not token:
        raise _UNAUTHENTICATED

    payload = decode_access_token(token)
    if not payload:
        raise _UNAUTHENTICATED

    try:
        user_id = uuid.UUID(payload["sub"])
        organization_id = uuid.UUID(payload["oid"])
    except (KeyError, ValueError, TypeError) as exc:
        raise _UNAUTHENTICATED from exc

    membership = db.execute(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.organization_id == organization_id,
        )
    ).scalar_one_or_none()
    if membership is None:
        # Membership revoked since the token was issued.
        raise _UNAUTHENTICATED

    user = db.get(User, user_id)
    organization = db.get(Organization, organization_id)
    if user is None or organization is None or not user.is_active:
        raise _UNAUTHENTICATED

    return Principal(user=user, membership=membership, organization=organization)


def require_write(principal: Principal = Depends(get_current_principal)) -> Principal:
    """Reject read-only members on mutating routes."""
    if not principal.can_write:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role does not permit this action",
        )
    return principal
