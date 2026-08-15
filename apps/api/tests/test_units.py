"""Unit tests for password hashing, tokens, and the storage backend."""

from __future__ import annotations

import uuid

import pytest

from app.security import create_access_token, decode_access_token, hash_password, verify_password
from app.storage import LocalStorage, StorageError, build_storage_key, sanitize_filename

# --- Passwords ----------------------------------------------------------------


def test_password_round_trip() -> None:
    hashed = hash_password("correct-horse-battery")
    assert verify_password("correct-horse-battery", hashed)
    assert not verify_password("wrong-password", hashed)


def test_hash_is_salted() -> None:
    assert hash_password("same-password") != hash_password("same-password")


def test_long_arabic_password_stays_fully_significant() -> None:
    """bcrypt truncates at 72 bytes; pre-hashing keeps every character significant.

    Arabic is two bytes per character in UTF-8, so a 40-character passphrase already
    exceeds bcrypt's limit. Without pre-hashing these two would collide.
    """
    base = "كلمة مرور طويلة جدا للاختبار في هذا النظام الجمركي"
    hashed = hash_password(base + "ألف")
    assert verify_password(base + "ألف", hashed)
    assert not verify_password(base + "باء", hashed)


def test_verify_rejects_malformed_hash() -> None:
    assert not verify_password("anything", "not-a-bcrypt-hash")


# --- Tokens -------------------------------------------------------------------


def test_token_round_trip() -> None:
    user_id, org_id = uuid.uuid4(), uuid.uuid4()
    payload = decode_access_token(create_access_token(user_id=user_id, organization_id=org_id))
    assert payload is not None
    assert payload["sub"] == str(user_id)
    assert payload["oid"] == str(org_id)


def test_tampered_token_returns_none() -> None:
    token = create_access_token(user_id=uuid.uuid4(), organization_id=uuid.uuid4())
    assert decode_access_token(token[:-4] + "AAAA") is None
    assert decode_access_token("not.a.token") is None


# --- Storage ------------------------------------------------------------------


def test_local_storage_round_trip(tmp_path) -> None:
    storage = LocalStorage(tmp_path)
    storage.put("a/b/c.pdf", b"contents", "application/pdf")

    assert storage.get("a/b/c.pdf") == b"contents"
    assert storage.healthy()

    storage.delete("a/b/c.pdf")
    with pytest.raises(StorageError):
        storage.get("a/b/c.pdf")


def test_local_storage_refuses_path_traversal(tmp_path) -> None:
    storage = LocalStorage(tmp_path / "root")
    with pytest.raises(StorageError):
        storage.put("../../escaped.pdf", b"nope", "application/pdf")
    with pytest.raises(StorageError):
        storage.get("../../../etc/passwd")


def test_sanitize_filename_strips_paths_and_unsafe_characters() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("in voice;rm -rf.pdf") == "in_voice_rm_-rf.pdf"
    assert sanitize_filename("") == "document"


def test_sanitize_filename_keeps_extension_for_non_latin_names() -> None:
    """An Arabic name reduces to nothing usable, but the extension must survive.

    ``documents.original_filename`` keeps the Arabic text verbatim; only the storage
    key is transliterated away.
    """
    assert sanitize_filename("فاتورة.pdf") == "document.pdf"
    assert sanitize_filename("قائمة التعبئة.xlsx") == "document.xlsx"
    # A hyphenated Arabic name must not collapse to a bare separator ("-.pdf").
    assert sanitize_filename("فاتورة-تجارية.pdf") == "document.pdf"
    # Latin names keep their internal separators.
    assert sanitize_filename("invoice-2026.tar.gz") == "invoice-2026.tar.gz"
    assert sanitize_filename("-invoice-.pdf") == "invoice.pdf"


def test_storage_key_is_scoped_by_organization_and_case() -> None:
    org_id, case_id, doc_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    key = build_storage_key(
        organization_id=org_id, case_id=case_id, document_id=doc_id, filename="invoice.pdf"
    )
    assert key == f"orgs/{org_id}/cases/{case_id}/documents/{doc_id}/invoice.pdf"
