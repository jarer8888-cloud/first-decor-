"""Document upload, SHA-256 duplicate detection, integrity, and isolation."""

from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient

from tests.conftest import PDF_BYTES, create_case, register, upload

ALL_KINDS = (
    "commercial_invoice",
    "packing_list",
    "bill_of_lading",
    "certificate_of_origin",
    "product_catalog",
    "technical_datasheet",
)


def test_upload_records_metadata_without_interpreting_the_file(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    response = upload(authed_client, case_id, filename="فاتورة-تجارية.pdf")

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["original_filename"] == "فاتورة-تجارية.pdf"
    assert body["sha256"] == hashlib.sha256(PDF_BYTES).hexdigest()
    assert body["size_bytes"] == len(PDF_BYTES)
    assert body["status"] == "uploaded"
    # Phase 0 performs no parsing, so page_count stays unknown rather than guessed.
    assert body["page_count"] is None


def test_all_six_document_kinds_are_accepted(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    for index, kind in enumerate(ALL_KINDS):
        response = upload(
            authed_client,
            case_id,
            kind=kind,
            filename=f"{kind}.pdf",
            # Distinct content, or per-case duplicate detection would reject it.
            content=PDF_BYTES + f"{index}".encode(),
        )
        assert response.status_code == 201, f"{kind}: {response.text}"

    assert len(authed_client.get(f"/api/v1/cases/{case_id}/documents").json()) == len(ALL_KINDS)


def test_first_upload_moves_case_from_draft_to_collecting_documents(
    authed_client: TestClient,
) -> None:
    case_id = create_case(authed_client)["id"]
    assert authed_client.get(f"/api/v1/cases/{case_id}").json()["status"] == "draft"

    upload(authed_client, case_id)
    assert (
        authed_client.get(f"/api/v1/cases/{case_id}").json()["status"] == "collecting_documents"
    )


def test_identical_file_in_same_case_is_rejected_as_duplicate(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    first = upload(authed_client, case_id, filename="invoice.pdf")
    assert first.status_code == 201

    # Same bytes, different filename — the hash is what matters.
    second = upload(authed_client, case_id, filename="invoice-copy.pdf")
    assert second.status_code == 409

    detail = second.json()["detail"]
    assert detail["sha256"] == hashlib.sha256(PDF_BYTES).hexdigest()
    assert detail["existing_document_id"] == first.json()["id"]
    assert detail["existing_filename"] == "invoice.pdf"

    # The rejected upload must not have created a second row.
    assert len(authed_client.get(f"/api/v1/cases/{case_id}/documents").json()) == 1


def test_identical_file_allowed_in_a_different_case(authed_client: TestClient) -> None:
    """Catalogs and datasheets are legitimately reused across shipments."""
    first_case = create_case(authed_client, reference="JO-CASE-1")["id"]
    second_case = create_case(authed_client, reference="JO-CASE-2")["id"]

    assert upload(authed_client, first_case, kind="product_catalog").status_code == 201
    assert upload(authed_client, second_case, kind="product_catalog").status_code == 201


def test_unsupported_content_type_is_rejected(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    response = upload(
        authed_client,
        case_id,
        filename="script.sh",
        content=b"#!/bin/sh\nrm -rf /\n",
        content_type="application/x-sh",
    )
    assert response.status_code == 415


def test_empty_file_is_rejected(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    assert upload(authed_client, case_id, content=b"").status_code == 400


def test_oversize_file_is_rejected(authed_client: TestClient, monkeypatch) -> None:
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "max_upload_bytes", 512, raising=True)

    case_id = create_case(authed_client)["id"]
    response = upload(authed_client, case_id, content=b"x" * 2048)
    assert response.status_code == 413


def test_upload_to_another_organizations_case_returns_404(client: TestClient) -> None:
    register(client, email="doc-a@example.com", organization_name="Org A")
    foreign_case_id = create_case(client)["id"]

    client.cookies.clear()
    register(client, email="doc-b@example.com", organization_name="Org B")

    assert upload(client, foreign_case_id).status_code == 404


def test_download_returns_original_bytes_and_verifies_integrity(
    authed_client: TestClient,
) -> None:
    case_id = create_case(authed_client)["id"]
    document_id = upload(authed_client, case_id, filename="شهادة-المنشأ.pdf").json()["id"]

    response = authed_client.get(f"/api/v1/documents/{document_id}/download")
    assert response.status_code == 200
    assert response.content == PDF_BYTES
    assert response.headers["x-content-sha256"] == hashlib.sha256(PDF_BYTES).hexdigest()
    # Arabic filenames survive via RFC 5987 encoding.
    assert "filename*=UTF-8''" in response.headers["content-disposition"]


def test_download_detects_tampered_storage(authed_client: TestClient) -> None:
    """If stored bytes no longer match the recorded hash, the file must not be served."""
    case_id = create_case(authed_client)["id"]
    document_id = upload(authed_client, case_id).json()["id"]

    from app.db import SessionLocal
    from app.models import Document
    from app.storage import get_storage

    session = SessionLocal()
    try:
        storage_key = session.get(Document, __import__("uuid").UUID(document_id)).storage_key
    finally:
        session.close()

    get_storage().put(storage_key, b"tampered content", "application/pdf")

    response = authed_client.get(f"/api/v1/documents/{document_id}/download")
    assert response.status_code == 500
    assert "integrity" in response.json()["detail"].lower()


def test_download_of_another_organizations_document_returns_404(client: TestClient) -> None:
    register(client, email="dl-a@example.com", organization_name="Org A")
    case_id = create_case(client)["id"]
    document_id = upload(client, case_id).json()["id"]

    client.cookies.clear()
    register(client, email="dl-b@example.com", organization_name="Org B")

    assert client.get(f"/api/v1/documents/{document_id}/download").status_code == 404
