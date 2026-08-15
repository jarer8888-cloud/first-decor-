"""Reference data, the audit trail, and health probes."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import create_case, register, upload

# --- Reference data -----------------------------------------------------------


def test_countries_are_bilingual(authed_client: TestClient) -> None:
    countries = authed_client.get("/api/v1/reference/countries").json()
    assert len(countries) > 50

    jordan = next(country for country in countries if country["alpha2"] == "JO")
    assert jordan["name_en"] == "Jordan"
    assert jordan["name_ar"] == "الأردن"
    assert jordan["alpha3"] == "JOR"


def test_only_jordan_is_a_supported_destination(authed_client: TestClient) -> None:
    destinations = authed_client.get(
        "/api/v1/reference/countries", params={"destinations_only": True}
    ).json()
    assert [country["alpha2"] for country in destinations] == ["JO"]


def test_non_destination_countries_are_still_listed(authed_client: TestClient) -> None:
    """Origin fields need the full list even though only Jordan is a destination."""
    countries = authed_client.get("/api/v1/reference/countries").json()
    china = next(country for country in countries if country["alpha2"] == "CN")
    assert china["is_supported_destination"] is False


def test_no_tariff_or_hs_reference_endpoints_exist(authed_client: TestClient) -> None:
    """Phase 0 must not expose classification or duty data in any form."""
    for path in (
        "/api/v1/reference/hs-codes",
        "/api/v1/reference/tariff-rates",
        "/api/v1/reference/duties",
    ):
        assert authed_client.get(path).status_code == 404, path


# --- Audit --------------------------------------------------------------------


def test_registration_and_login_are_audited(client: TestClient) -> None:
    register(client, email="audited@example.com")
    actions = [entry["action"] for entry in client.get("/api/v1/audit").json()]
    assert "organization.created" in actions
    assert "user.registered" in actions


def test_case_and_document_events_are_audited(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    upload(authed_client, case_id)

    entries = authed_client.get("/api/v1/audit").json()
    actions = [entry["action"] for entry in entries]

    assert "case.created" in actions
    assert "document.uploaded" in actions
    assert "case.status_changed" in actions
    # Every entry names an actor.
    assert all(entry["actor_user_id"] for entry in entries)


def test_duplicate_upload_attempt_is_audited(authed_client: TestClient) -> None:
    case_id = create_case(authed_client)["id"]
    upload(authed_client, case_id)
    upload(authed_client, case_id)  # rejected

    actions = [entry["action"] for entry in authed_client.get("/api/v1/audit").json()]
    assert "document.duplicate_rejected" in actions


def test_failed_login_is_audited_without_an_organization(client: TestClient) -> None:
    register(client, email="failaudit@example.com", password="correct-horse-battery")
    client.post("/api/v1/auth/login", json={"email": "failaudit@example.com", "password": "nope"})

    # The failure is recorded with no organisation, so it is absent from the org trail.
    actions = [entry["action"] for entry in client.get("/api/v1/audit").json()]
    assert "auth.login_failed" not in actions

    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import AuditLog

    session = SessionLocal()
    try:
        recorded = session.execute(
            select(AuditLog.action).where(AuditLog.action == "auth.login_failed")
        ).first()
        assert recorded is not None
    finally:
        session.close()


def test_audit_is_scoped_to_the_organization(client: TestClient) -> None:
    register(client, email="audit-a@example.com", organization_name="Org A")
    create_case(client, reference="A-CASE")

    client.cookies.clear()
    register(client, email="audit-b@example.com", organization_name="Org B")

    entity_ids = [entry["entity_id"] for entry in client.get("/api/v1/audit").json()]
    assert "A-CASE" not in str(entity_ids)
    assert all(entry["action"] != "case.created" for entry in client.get("/api/v1/audit").json())


# --- Health -------------------------------------------------------------------


def test_liveness_needs_no_dependencies(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["phase"] == "0"


def test_readiness_reports_each_dependency(client: TestClient) -> None:
    body = client.get("/health/ready").json()
    assert body["database"] == "ok"
    assert body["storage"] == "ok"
    assert body["storage_backend"] == "local"
    # Redis has no Phase 0 consumer; tests point it at a closed port, and readiness
    # must report that without failing.
    assert body["redis"].startswith("unavailable")
    assert body["status"] == "ready"
