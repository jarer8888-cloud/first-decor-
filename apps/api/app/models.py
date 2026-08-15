"""Phase 0 data model.

Seven tables only. Nothing here relates to extraction, classification, valuation, or
tariffs — those belong to later phases (see CLAUDE.md).

Enum columns use ``native_enum=False`` so they render as VARCHAR + CHECK. Values that
later phases will need are declared now, so adding them costs a constraint change
rather than a Postgres enum migration.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, JSONType


class MemberRole(enum.StrEnum):
    owner = "owner"
    analyst = "analyst"
    viewer = "viewer"


class CaseStatus(enum.StrEnum):
    draft = "draft"
    collecting_documents = "collecting_documents"
    # Reserved for later phases; Phase 0 never writes these.
    under_analysis = "under_analysis"
    reviewed = "reviewed"
    closed = "closed"


class DocumentKind(enum.StrEnum):
    commercial_invoice = "commercial_invoice"
    packing_list = "packing_list"
    bill_of_lading = "bill_of_lading"
    certificate_of_origin = "certificate_of_origin"
    product_catalog = "product_catalog"
    technical_datasheet = "technical_datasheet"
    other = "other"


class DocumentStatus(enum.StrEnum):
    uploaded = "uploaded"
    # Reserved for the Phase 1 extraction pipeline; Phase 0 never writes these.
    queued = "queued"
    processing = "processing"
    processed = "processed"
    failed = "failed"


def _enum(python_enum: type[enum.Enum], name: str) -> sa.Enum:
    """VARCHAR + CHECK rather than a native Postgres enum.

    ``create_constraint=True`` is required explicitly: SQLAlchemy defaults it to False,
    which would leave an unvalidated VARCHAR. The CHECK means a bug cannot persist an
    unknown document kind or status. Adding a value later is a constraint change rather
    than a Postgres enum migration, and every value later phases need is already
    declared above.
    """
    return sa.Enum(
        python_enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda e: [member.value for member in e],
    )


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)


_ts = sa.DateTime(timezone=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(_ts, server_default=sa.func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        _ts, server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False
    )


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    slug: Mapped[str] = mapped_column(sa.String(80), nullable=False, unique=True)
    default_locale: Mapped[str] = mapped_column(sa.String(5), nullable=False, default="ar")

    memberships: Mapped[list[Membership]] = relationship(back_populates="organization")


class User(TimestampMixin, Base):
    __tablename__ = "users"
    # The application lower-cases on write; this makes the database enforce it, so the
    # unique constraint is genuinely case-insensitive even if something bypasses the app.
    __table_args__ = (
        sa.CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(sa.String(320), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    hashed_password: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    preferred_locale: Mapped[str] = mapped_column(sa.String(5), nullable=False, default="ar")
    last_login_at: Mapped[datetime | None] = mapped_column(_ts, nullable=True)

    memberships: Mapped[list[Membership]] = relationship(back_populates="user")


class Membership(TimestampMixin, Base):
    """Join between a user and an organisation. Carries the role."""

    __tablename__ = "memberships"
    __table_args__ = (
        sa.UniqueConstraint("user_id", "organization_id", name="uq_membership_user_org"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[MemberRole] = mapped_column(
        _enum(MemberRole, "member_role"), nullable=False, default=MemberRole.analyst
    )

    user: Mapped[User] = relationship(back_populates="memberships")
    organization: Mapped[Organization] = relationship(back_populates="memberships")


class Country(Base):
    """ISO 3166-1 reference data, bilingual.

    ``is_supported_destination`` is the extensibility hook for destination countries:
    V1 sets it only for Jordan (JO). Supporting another destination is a seed change,
    never a code change — business logic must read this flag, never hardcode a code.
    """

    __tablename__ = "countries"

    alpha2: Mapped[str] = mapped_column(sa.String(2), primary_key=True)
    alpha3: Mapped[str] = mapped_column(sa.String(3), nullable=False, unique=True)
    name_en: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    name_ar: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    is_supported_destination: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, default=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(_ts, server_default=sa.func.now(), nullable=False)


class Case(TimestampMixin, Base):
    """One import shipment / declaration file. The unit of work users operate on."""

    __tablename__ = "cases"
    __table_args__ = (
        sa.UniqueConstraint("organization_id", "reference", name="uq_case_org_reference"),
        sa.Index("ix_cases_org_created", "organization_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reference: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    importer_name: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    importer_tax_id: Mapped[str | None] = mapped_column(sa.String(60), nullable=True)
    destination_country: Mapped[str] = mapped_column(
        sa.ForeignKey("countries.alpha2"), nullable=False
    )
    status: Mapped[CaseStatus] = mapped_column(
        _enum(CaseStatus, "case_status"), nullable=False, default=CaseStatus.draft
    )
    notes: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    documents: Mapped[list[Document]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )


class Document(TimestampMixin, Base):
    """An uploaded source document. The file itself is immutable (CLAUDE.md rule 3).

    ``sha256`` is unique per case: re-uploading the same file into one case is rejected,
    while the same file may legitimately appear in different cases — product catalogs
    and datasheets are reused across shipments.
    """

    __tablename__ = "documents"
    __table_args__ = (
        sa.UniqueConstraint("case_id", "sha256", name="uq_document_case_sha256"),
        sa.Index("ix_documents_sha256", "sha256"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    case_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[DocumentKind] = mapped_column(_enum(DocumentKind, "document_kind"), nullable=False)
    original_filename: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    storage_key: Mapped[str] = mapped_column(sa.String(700), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    # Populated by the Phase 1 pipeline; always NULL in Phase 0 rather than guessed.
    page_count: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    status: Mapped[DocumentStatus] = mapped_column(
        _enum(DocumentStatus, "document_status"), nullable=False, default=DocumentStatus.uploaded
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    case: Mapped[Case] = relationship(back_populates="documents")


class AuditLog(Base):
    """Append-only record of state changes and authentication events."""

    __tablename__ = "audit_log"
    __table_args__ = (sa.Index("ix_audit_org_created", "organization_id", "created_at"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(sa.String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(sa.String(80), nullable=True)
    before: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(sa.String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(_ts, server_default=sa.func.now(), nullable=False)
