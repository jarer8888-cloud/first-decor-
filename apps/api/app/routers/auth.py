"""Registration, login, logout, and session introspection."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.audit import AuditAction
from app.config import get_settings
from app.db import get_db
from app.deps import Principal, get_current_principal
from app.models import MemberRole, Membership, Organization, User
from app.schemas import (
    LoginRequest,
    OrganizationOut,
    RegisterRequest,
    SessionOut,
    UserOut,
)
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_INVALID_CREDENTIALS = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password"
)


def _slugify(name: str) -> str:
    """ASCII slug, with a stable fallback for names that carry no ASCII (e.g. Arabic)."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:60] or f"org-{uuid.uuid4().hex[:10]}"


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    slug = base
    while db.execute(select(Organization.id).where(Organization.slug == slug)).first():
        slug = f"{base[:52]}-{uuid.uuid4().hex[:6]}"
    return slug


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        # The browser reaches the API same-origin through the Next.js proxy, so Lax is
        # sufficient and avoids requiring Secure in local development.
        samesite="lax",
        secure=settings.is_production,
        max_age=settings.access_token_ttl_minutes * 60,
        path="/",
    )


def _session_payload(user: User, organization: Organization, role: MemberRole) -> SessionOut:
    return SessionOut(
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(organization),
        role=role,
    )


@router.post("/register", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SessionOut:
    """Bootstrap an organisation with its first (owner) user.

    Phase 0 has no invitation flow; additional members are added directly in the
    database until that arrives.
    """
    email = payload.email.lower()
    existing = db.execute(
        select(User.id).where(func.lower(User.email) == email)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists"
        )

    organization = Organization(
        name=payload.organization_name.strip(),
        slug=_unique_slug(db, payload.organization_name),
        default_locale=payload.preferred_locale,
    )
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        preferred_locale=payload.preferred_locale,
    )
    db.add_all([organization, user])
    db.flush()

    membership = Membership(
        user_id=user.id, organization_id=organization.id, role=MemberRole.owner
    )
    db.add(membership)
    db.flush()

    audit.record(
        db,
        action=AuditAction.ORGANIZATION_CREATED,
        entity_type="organization",
        entity_id=organization.id,
        organization_id=organization.id,
        actor_user_id=user.id,
        after={"name": organization.name, "slug": organization.slug},
        request=request,
    )
    audit.record(
        db,
        action=AuditAction.USER_REGISTERED,
        entity_type="user",
        entity_id=user.id,
        organization_id=organization.id,
        actor_user_id=user.id,
        after={"email": user.email, "role": MemberRole.owner.value},
        request=request,
    )
    db.commit()

    _set_session_cookie(
        response, create_access_token(user_id=user.id, organization_id=organization.id)
    )
    return _session_payload(user, organization, MemberRole.owner)


@router.post("/login", response_model=SessionOut)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SessionOut:
    email = payload.email.lower()
    user = db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none()

    credentials_ok = (
        user is not None
        and user.is_active
        and verify_password(payload.password, user.hashed_password)
    )
    if not credentials_ok:
        # Audited without revealing whether the account exists.
        audit.record(
            db,
            action=AuditAction.LOGIN_FAILED,
            entity_type="user",
            entity_id=user.id if user else None,
            actor_user_id=user.id if user else None,
            after={"email": email},
            request=request,
        )
        db.commit()
        raise _INVALID_CREDENTIALS

    membership = db.execute(
        select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at)
    ).scalars().first()
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not a member of any organisation",
        )

    organization = db.get(Organization, membership.organization_id)
    user.last_login_at = datetime.now(UTC)

    audit.record(
        db,
        action=AuditAction.LOGIN_SUCCEEDED,
        entity_type="user",
        entity_id=user.id,
        organization_id=organization.id,
        actor_user_id=user.id,
        request=request,
    )
    db.commit()

    _set_session_cookie(
        response, create_access_token(user_id=user.id, organization_id=organization.id)
    )
    return _session_payload(user, organization, membership.role)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
) -> None:
    audit.record(
        db,
        action=AuditAction.LOGOUT,
        entity_type="user",
        entity_id=principal.user.id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        request=request,
    )
    db.commit()
    # Cookie clearing rides on the injected response, which FastAPI merges into the 204.
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me", response_model=SessionOut)
def me(principal: Principal = Depends(get_current_principal)) -> SessionOut:
    return _session_payload(principal.user, principal.organization, principal.role)
