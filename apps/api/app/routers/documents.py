"""Document upload, listing, and download.

Phase 0 stores documents and nothing more: no OCR, no text extraction, no parsing.
``page_count`` stays NULL rather than being guessed, and ``status`` stays ``uploaded``.
"""

from __future__ import annotations

import hashlib
import uuid
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.audit import AuditAction
from app.config import get_settings
from app.db import get_db
from app.deps import Principal, get_current_principal, require_write
from app.models import Case, CaseStatus, Document, DocumentKind, DocumentStatus
from app.routers.cases import load_case_for_org
from app.schemas import DocumentOut
from app.storage import (
    StorageBackend,
    StorageError,
    build_storage_key,
    get_storage,
    sanitize_filename,
)

router = APIRouter(prefix="/api/v1", tags=["documents"])

_CHUNK = 1024 * 1024
DOCUMENT_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Document not found"
)


def _read_upload(upload: UploadFile, max_bytes: int) -> bytes:
    """Read the upload with a hard size ceiling, streaming in chunks."""
    parts: list[bytes] = []
    total = 0
    while chunk := upload.file.read(_CHUNK):
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,  # numeric: Starlette renamed this constant
                detail=f"File exceeds the maximum upload size of {max_bytes} bytes",
            )
        parts.append(chunk)
    if total == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty"
        )
    return b"".join(parts)


def _content_disposition(filename: str) -> str:
    """RFC 5987 disposition so Arabic filenames survive the round trip.

    ``filename*`` carries the original name; the plain ``filename`` is the ASCII
    fallback for clients that ignore the extended form.
    """
    return (
        f'attachment; filename="{sanitize_filename(filename)}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )


@router.post(
    "/cases/{case_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    case_id: uuid.UUID,
    request: Request,
    kind: DocumentKind = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_write),
    storage: StorageBackend = Depends(get_storage),
) -> DocumentOut:
    settings = get_settings()
    case = load_case_for_org(db, case_id, principal.organization.id)

    filename = (file.filename or "").strip()
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="A filename is required"
        )

    content_type = (file.content_type or "application/octet-stream").split(";")[0].strip()
    if content_type not in settings.allowed_content_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{content_type}'",
        )

    data = _read_upload(file, settings.max_upload_bytes)
    digest = hashlib.sha256(data).hexdigest()

    # Duplicate detection is per case: the same file in a different case is legitimate
    # (catalogs and datasheets are reused across shipments).
    existing = db.execute(
        select(Document).where(Document.case_id == case.id, Document.sha256 == digest)
    ).scalar_one_or_none()
    if existing is not None:
        audit.record(
            db,
            action=AuditAction.DOCUMENT_DUPLICATE_REJECTED,
            entity_type="document",
            entity_id=existing.id,
            organization_id=principal.organization.id,
            actor_user_id=principal.user.id,
            after={"sha256": digest, "attempted_filename": filename},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "This file has already been uploaded to this case",
                "sha256": digest,
                "existing_document_id": str(existing.id),
                "existing_filename": existing.original_filename,
            },
        )

    document_id = uuid.uuid4()
    storage_key = build_storage_key(
        organization_id=principal.organization.id,
        case_id=case.id,
        document_id=document_id,
        filename=filename,
    )

    # Write the object before the row. An object with no row is recoverable garbage;
    # a row pointing at a missing object is a broken document.
    try:
        storage.put(storage_key, data, content_type)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Document storage failed: {exc}"
        ) from exc

    document = Document(
        id=document_id,
        case_id=case.id,
        kind=kind,
        original_filename=filename,
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=len(data),
        sha256=digest,
        page_count=None,  # Phase 1 populates this; never guessed here.
        status=DocumentStatus.uploaded,
        uploaded_by=principal.user.id,
    )
    db.add(document)

    previous_status = case.status
    if case.status == CaseStatus.draft:
        case.status = CaseStatus.collecting_documents

    audit.record(
        db,
        action=AuditAction.DOCUMENT_UPLOADED,
        entity_type="document",
        entity_id=document_id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        after={
            "case_id": str(case.id),
            "kind": kind.value,
            "filename": filename,
            "sha256": digest,
            "size_bytes": len(data),
        },
        request=request,
    )
    if previous_status != case.status:
        audit.record(
            db,
            action=AuditAction.CASE_STATUS_CHANGED,
            entity_type="case",
            entity_id=case.id,
            organization_id=principal.organization.id,
            actor_user_id=principal.user.id,
            before={"status": previous_status.value},
            after={"status": case.status.value},
            request=request,
        )

    try:
        db.commit()
    except IntegrityError:
        # Lost a race against a concurrent identical upload; the unique constraint on
        # (case_id, sha256) is the authority. Clean up the object we just wrote.
        db.rollback()
        try:
            storage.delete(storage_key)
        except StorageError:
            pass
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "This file has already been uploaded to this case",
                "sha256": digest,
            },
        ) from None

    return DocumentOut.model_validate(document)


@router.get("/cases/{case_id}/documents", response_model=list[DocumentOut])
def list_documents(
    case_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
) -> list[Document]:
    case = load_case_for_org(db, case_id, principal.organization.id)
    return list(
        db.execute(
            select(Document).where(Document.case_id == case.id).order_by(Document.created_at)
        )
        .scalars()
        .all()
    )


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    document = db.execute(
        select(Document)
        .join(Case, Case.id == Document.case_id)
        .where(Document.id == document_id, Case.organization_id == principal.organization.id)
    ).scalar_one_or_none()
    if document is None:
        raise DOCUMENT_NOT_FOUND

    try:
        data = storage.get(document.storage_key)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Document unavailable: {exc}"
        ) from exc

    # Verify integrity on retrieval (CLAUDE.md rule 3). A mismatch means the evidence
    # can no longer be trusted, so refuse to serve it rather than return it silently.
    if hashlib.sha256(data).hexdigest() != document.sha256:
        audit.record(
            db,
            action=AuditAction.DOCUMENT_INTEGRITY_FAILED,
            entity_type="document",
            entity_id=document.id,
            organization_id=principal.organization.id,
            actor_user_id=principal.user.id,
            after={"expected_sha256": document.sha256},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stored document failed its integrity check and was not served",
        )

    audit.record(
        db,
        action=AuditAction.DOCUMENT_DOWNLOADED,
        entity_type="document",
        entity_id=document.id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        request=request,
    )
    db.commit()

    return Response(
        content=data,
        media_type=document.content_type,
        headers={
            "Content-Disposition": _content_disposition(document.original_filename),
            "X-Content-SHA256": document.sha256,
        },
    )
