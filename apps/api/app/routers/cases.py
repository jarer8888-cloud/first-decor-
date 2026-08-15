"""Case CRUD. Every query is scoped to the caller's organisation."""

from __future__ import annotations

import uuid

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.audit import AuditAction
from app.db import get_db
from app.deps import Principal, get_current_principal, require_write
from app.models import Case, CaseStatus, Country, Document
from app.schemas import CaseCreate, CaseDetailOut, CaseOut, DocumentOut

router = APIRouter(prefix="/api/v1/cases", tags=["cases"])

CASE_NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")


def load_case_for_org(db: Session, case_id: uuid.UUID, organization_id: uuid.UUID) -> Case:
    """Fetch a case within an organisation, or raise 404.

    A case belonging to another organisation is reported as *not found* rather than
    forbidden — the response must not disclose that it exists.
    """
    case = db.execute(
        select(Case).where(Case.id == case_id, Case.organization_id == organization_id)
    ).scalar_one_or_none()
    if case is None:
        raise CASE_NOT_FOUND
    return case


def _document_counts(db: Session, case_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not case_ids:
        return {}
    rows = db.execute(
        select(Document.case_id, sa.func.count())
        .where(Document.case_id.in_(case_ids))
        .group_by(Document.case_id)
    ).all()
    return dict(rows)


@router.post("", response_model=CaseDetailOut, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_write),
) -> CaseDetailOut:
    country = db.get(Country, payload.destination_country)
    if country is None:
        raise HTTPException(
            status_code=422,  # numeric: Starlette renamed this constant
            detail=f"Unknown country code '{payload.destination_country}'",
        )
    if not country.is_supported_destination:
        # Read from reference data, never a hardcoded country check.
        supported = db.execute(
            select(Country.alpha2).where(Country.is_supported_destination.is_(True))
        ).scalars().all()
        raise HTTPException(
            status_code=422,  # numeric: Starlette renamed this constant
            detail=(
                f"'{country.alpha2}' is not a supported destination. "
                f"Supported: {', '.join(sorted(supported)) or 'none configured'}"
            ),
        )

    duplicate = db.execute(
        select(Case.id).where(
            Case.organization_id == principal.organization.id,
            Case.reference == payload.reference,
        )
    ).first()
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A case with reference '{payload.reference}' already exists",
        )

    case = Case(
        organization_id=principal.organization.id,
        reference=payload.reference,
        importer_name=payload.importer_name,
        importer_tax_id=payload.importer_tax_id,
        destination_country=country.alpha2,
        status=CaseStatus.draft,
        notes=payload.notes,
        created_by=principal.user.id,
    )
    db.add(case)
    db.flush()

    audit.record(
        db,
        action=AuditAction.CASE_CREATED,
        entity_type="case",
        entity_id=case.id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        after={
            "reference": case.reference,
            "importer_name": case.importer_name,
            "destination_country": case.destination_country,
        },
        request=request,
    )
    db.commit()

    return CaseDetailOut.model_validate(case).model_copy(
        update={"document_count": 0, "documents": []}
    )


@router.get("", response_model=list[CaseOut])
def list_cases(
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
    limit: int = 100,
    offset: int = 0,
) -> list[CaseOut]:
    cases = list(
        db.execute(
            select(Case)
            .where(Case.organization_id == principal.organization.id)
            .order_by(Case.created_at.desc())
            .limit(min(max(limit, 1), 200))
            .offset(max(offset, 0))
        )
        .scalars()
        .all()
    )
    counts = _document_counts(db, [case.id for case in cases])
    return [
        CaseOut.model_validate(case).model_copy(update={"document_count": counts.get(case.id, 0)})
        for case in cases
    ]


@router.get("/{case_id}", response_model=CaseDetailOut)
def get_case(
    case_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
) -> CaseDetailOut:
    case = load_case_for_org(db, case_id, principal.organization.id)
    documents = list(
        db.execute(
            select(Document).where(Document.case_id == case.id).order_by(Document.created_at)
        )
        .scalars()
        .all()
    )
    return CaseDetailOut.model_validate(case).model_copy(
        update={
            "document_count": len(documents),
            "documents": [DocumentOut.model_validate(doc) for doc in documents],
        }
    )
