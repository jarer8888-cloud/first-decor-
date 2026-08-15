"""Authentication, session handling, and organisation bootstrap."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import get_settings
from tests.conftest import register

PASSWORD = "correct-horse-battery"


def test_register_creates_organization_and_session(client: TestClient) -> None:
    body = register(client, email="owner@example.com", organization_name="Petra Logistics")

    assert body["user"]["email"] == "owner@example.com"
    assert body["organization"]["name"] == "Petra Logistics"
    assert body["organization"]["slug"] == "petra-logistics"
    assert body["role"] == "owner"
    assert get_settings().session_cookie_name in client.cookies


def test_register_normalizes_email_case(client: TestClient) -> None:
    register(client, email="Mixed.Case@Example.COM")
    assert client.get("/api/v1/auth/me").json()["user"]["email"] == "mixed.case@example.com"


def test_register_rejects_duplicate_email(client: TestClient) -> None:
    register(client, email="dupe@example.com")
    response = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Another Org",
            "full_name": "Someone Else",
            "email": "DUPE@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 409


def test_arabic_organization_name_gets_usable_slug(client: TestClient) -> None:
    """An Arabic name yields no ASCII slug, so a stable fallback must be generated."""
    body = register(client, organization_name="شركة عمّان للتخليص الجمركي")
    assert body["organization"]["slug"].startswith("org-")
    assert body["organization"]["name"] == "شركة عمّان للتخليص الجمركي"


def test_login_succeeds_and_returns_session(client: TestClient) -> None:
    register(client, email="login@example.com", password=PASSWORD)
    client.cookies.clear()

    response = client.post(
        "/api/v1/auth/login", json={"email": "login@example.com", "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.json()["organization"]["name"] == "Amman Customs Brokers"
    assert client.get("/api/v1/auth/me").status_code == 200


def test_login_rejects_wrong_password(client: TestClient) -> None:
    register(client, email="wrong@example.com", password=PASSWORD)
    client.cookies.clear()

    response = client.post(
        "/api/v1/auth/login", json={"email": "wrong@example.com", "password": "not-the-password"}
    )
    assert response.status_code == 401
    # The message must not reveal whether the account exists.
    assert "email or password" in response.json()["detail"].lower()


def test_login_rejects_unknown_email_identically(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert response.status_code == 401
    assert "email or password" in response.json()["detail"].lower()


def test_logout_clears_session(client: TestClient) -> None:
    register(client)
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_protected_routes_require_authentication(client: TestClient) -> None:
    for method, path in (
        ("get", "/api/v1/auth/me"),
        ("get", "/api/v1/cases"),
        ("get", "/api/v1/audit"),
        ("get", "/api/v1/reference/countries"),
    ):
        assert getattr(client, method)(path).status_code == 401, path


def test_tampered_token_is_rejected(client: TestClient) -> None:
    register(client)
    cookie_name = get_settings().session_cookie_name
    client.cookies.set(cookie_name, client.cookies[cookie_name][:-4] + "AAAA")
    assert client.get("/api/v1/auth/me").status_code == 401


def test_short_password_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Org",
            "full_name": "Person",
            "email": "short@example.com",
            "password": "short",
        },
    )
    assert response.status_code == 422


def test_unsupported_locale_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Org",
            "full_name": "Person",
            "email": "locale@example.com",
            "password": PASSWORD,
            "preferred_locale": "fr",
        },
    )
    assert response.status_code == 422
