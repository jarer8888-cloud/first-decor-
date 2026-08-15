"""Case creation, destination validation, and organisation isolation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import create_case, register


def test_create_case_with_jordan_destination(authed_client: TestClient) -> None:
    body = create_case(
        authed_client,
        reference="JO-2026-0001",
        importer_name="شركة الديكور الأولى",
        importer_tax_id="1234567",
    )

    assert body["reference"] == "JO-2026-0001"
    assert body["importer_name"] == "شركة الديكور الأولى"
    assert body["destination_country"] == "JO"
    assert body["status"] == "draft"
    assert body["document_count"] == 0


def test_destination_other_than_jordan_is_rejected(authed_client: TestClient) -> None:
    """V1 supports Jordan only, enforced from reference data rather than a hardcoded check."""
    response = authed_client.post(
        "/api/v1/cases",
        json={"reference": "X-1", "importer_name": "Importer", "destination_country": "AE"},
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "not a supported destination" in detail
    assert "JO" in detail


def test_unknown_country_code_is_rejected(authed_client: TestClient) -> None:
    response = authed_client.post(
        "/api/v1/cases",
        json={"reference": "X-2", "importer_name": "Importer", "destination_country": "ZZ"},
    )
    assert response.status_code == 422
    assert "Unknown country code" in response.json()["detail"]


def test_destination_country_is_case_insensitive(authed_client: TestClient) -> None:
    assert create_case(authed_client, destination_country="jo")["destination_country"] == "JO"


def test_duplicate_reference_within_organization_is_rejected(authed_client: TestClient) -> None:
    create_case(authed_client, reference="JO-DUP-1")
    response = authed_client.post(
        "/api/v1/cases",
        json={"reference": "JO-DUP-1", "importer_name": "Importer", "destination_country": "JO"},
    )
    assert response.status_code == 409


def test_same_reference_allowed_in_different_organizations(client: TestClient) -> None:
    """References are unique per organisation, not globally."""
    register(client, email="org-a@example.com", organization_name="Org A")
    create_case(client, reference="SHARED-REF")

    client.cookies.clear()
    register(client, email="org-b@example.com", organization_name="Org B")
    assert create_case(client, reference="SHARED-REF")["reference"] == "SHARED-REF"


def test_blank_reference_is_rejected(authed_client: TestClient) -> None:
    response = authed_client.post(
        "/api/v1/cases",
        json={"reference": "   ", "importer_name": "Importer", "destination_country": "JO"},
    )
    assert response.status_code == 422


def test_list_returns_only_own_organization_cases(client: TestClient) -> None:
    register(client, email="isolated-a@example.com", organization_name="Org A")
    create_case(client, reference="A-ONLY")

    client.cookies.clear()
    register(client, email="isolated-b@example.com", organization_name="Org B")
    create_case(client, reference="B-ONLY")

    references = [case["reference"] for case in client.get("/api/v1/cases").json()]
    assert references == ["B-ONLY"]


def test_reading_another_organizations_case_returns_404_not_403(client: TestClient) -> None:
    """Existence must not be disclosed across organisations (CLAUDE.md)."""
    register(client, email="owner-a@example.com", organization_name="Org A")
    foreign_case_id = create_case(client)["id"]

    client.cookies.clear()
    register(client, email="owner-b@example.com", organization_name="Org B")

    response = client.get(f"/api/v1/cases/{foreign_case_id}")
    assert response.status_code == 404


def test_get_case_includes_documents_list(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    body = authed_client.get(f"/api/v1/cases/{case_id}").json()
    assert body["documents"] == []
    assert body["document_count"] == 0
