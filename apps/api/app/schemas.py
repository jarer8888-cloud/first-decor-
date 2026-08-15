"""API request and response schemas.

Field names state what a value *is*. Phase 0 carries no derived values, but the naming
discipline starts here: anything added later that is inferred rather than read from a
document must say so in its name (CLAUDE.md rule 5).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import CaseStatus, DocumentKind, DocumentStatus, MemberRole

LOCALES = ("ar", "en")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth ---------------------------------------------------------------------


class RegisterRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    preferred_locale: str = "ar"

    @field_validator("preferred_locale")
    @classmethod
    def _locale(cls, value: str) -> str:
        if value not in LOCALES:
            raise ValueError(f"locale must be one of {LOCALES}")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class OrganizationOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    default_locale: str


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    preferred_locale: str


class SessionOut(BaseModel):
    user: UserOut
    organization: OrganizationOut
    role: MemberRole


# --- Reference data -----------------------------------------------------------


class CountryOut(ORMModel):
    alpha2: str
    alpha3: str
    name_en: str
    name_ar: str
    is_supported_destination: bool


# --- Cases --------------------------------------------------------------------


class CaseCreate(BaseModel):
    reference: str = Field(min_length=1, max_length=80)
    importer_name: str = Field(min_length=2, max_length=200)
    importer_tax_id: str | None = Field(default=None, max_length=60)
    # Validated against countries.is_supported_destination, not a hardcoded value.
    destination_country: str = Field(min_length=2, max_length=2)
    notes: str | None = None

    @field_validator("destination_country")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.upper()

    @field_validator("reference", "importer_name")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped


class CaseOut(ORMModel):
    id: uuid.UUID
    reference: str
    importer_name: str
    importer_tax_id: str | None
    destination_country: str
    status: CaseStatus
    notes: str | None
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class DocumentOut(ORMModel):
    id: uuid.UUID
    case_id: uuid.UUID
    kind: DocumentKind
    original_filename: str
    content_type: str
    size_bytes: int
    sha256: str
    page_count: int | None
    status: DocumentStatus
    created_at: datetime


class CaseDetailOut(CaseOut):
    documents: list[DocumentOut] = []


class DuplicateDocumentDetail(BaseModel):
    """Returned with 409 when the same file is re-uploaded into one case."""

    message: str
    sha256: str
    existing_document_id: uuid.UUID
    existing_filename: str


# --- Audit --------------------------------------------------------------------


class AuditEntryOut(ORMModel):
    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: str | None
    actor_user_id: uuid.UUID | None
    ip_address: str | None
    created_at: datetime


# --- Health -------------------------------------------------------------------


class ReadinessOut(BaseModel):
    status: str
    database: str
    redis: str
    storage: str
    storage_backend: str
