"""Test fixtures.

Environment variables are set before any application import, because the engine and
storage backend are resolved at import time.

Tests run against PostgreSQL when ``TEST_DATABASE_URL`` is set (what CI does) and fall
back to a temporary SQLite file otherwise, so the suite needs no running server. The
schema is built by running the real Alembic migrations, so every test run also verifies
that migrations apply cleanly.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="cda-tests-"))

os.environ["APP_ENV"] = "test"
# 32+ bytes so tests exercise a realistically-sized signing key.
os.environ["SECRET_KEY"] = "test-secret-not-for-production-0123456789"
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", f"sqlite+pysqlite:///{_TMP / 'test.db'}"
)
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_DIR"] = str(_TMP / "documents")
# Point Redis somewhere closed so the readiness probe exercises its failure path.
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:65530/0")

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_countries  # noqa: E402

# Order matters: children before parents.
_TABLES_TO_CLEAR = (
    "audit_log",
    "documents",
    "cases",
    "memberships",
    "users",
    "organizations",
)


def _has_schema() -> bool:
    with engine.connect() as connection:
        return engine.dialect.has_table(connection, "alembic_version")


@pytest.fixture(scope="session", autouse=True)
def _database() -> None:
    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "alembic"))

    # A reused test database is rebuilt from scratch, which also exercises downgrade.
    if _has_schema():
        command.downgrade(config, "base")
    command.upgrade(config, "head")

    db = SessionLocal()
    try:
        seed_countries(db)
        db.commit()
    finally:
        db.close()


@pytest.fixture(autouse=True)
def _clean_tables() -> None:
    """Give every test a clean slate. Reference data (countries) is preserved."""
    with engine.begin() as connection:
        for table in _TABLES_TO_CLEAR:
            connection.execute(text(f"DELETE FROM {table}"))
    yield


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def register(
    client: TestClient,
    *,
    email: str | None = None,
    organization_name: str = "Amman Customs Brokers",
    password: str = "correct-horse-battery",
    full_name: str = "Test Analyst",
) -> dict:
    """Register an organisation + owner. The client is authenticated afterwards."""
    response = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": organization_name,
            "full_name": full_name,
            "email": email or f"user-{uuid.uuid4().hex[:8]}@example.com",
            "password": password,
            "preferred_locale": "ar",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_case(client: TestClient, **overrides) -> dict:
    payload = {
        "reference": f"JO-{uuid.uuid4().hex[:8].upper()}",
        "importer_name": "شركة الديكور الأولى",
        "destination_country": "JO",
    }
    payload.update(overrides)
    response = client.post("/api/v1/cases", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def authed_client(client: TestClient) -> TestClient:
    register(client)
    return client


PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def upload(
    client: TestClient,
    case_id: str,
    *,
    kind: str = "commercial_invoice",
    filename: str = "invoice.pdf",
    content: bytes = PDF_BYTES,
    content_type: str = "application/pdf",
):
    return client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"kind": kind},
        files={"file": (filename, content, content_type)},
    )
