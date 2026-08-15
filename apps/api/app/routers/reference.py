"""Reference data.

Phase 0 exposes countries only. There is deliberately no tariff, HS, or duty reference
data here — see CLAUDE.md.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import Principal, get_current_principal
from app.models import Country
from app.schemas import CountryOut

router = APIRouter(prefix="/api/v1/reference", tags=["reference"])


@router.get("/countries", response_model=list[CountryOut])
def list_countries(
    destinations_only: bool = False,
    db: Session = Depends(get_db),
    _: Principal = Depends(get_current_principal),
) -> list[Country]:
    """List countries, optionally only those supported as a destination.

    In V1 ``destinations_only=true`` returns Jordan alone. Supporting another
    destination is a seed change to ``countries.is_supported_destination``.
    """
    stmt = select(Country).order_by(Country.name_en)
    if destinations_only:
        stmt = stmt.where(Country.is_supported_destination.is_(True))
    return list(db.execute(stmt).scalars().all())
