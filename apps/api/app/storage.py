"""Document storage abstraction.

Two backends: ``s3`` (MinIO / S3-compatible, used by Compose) and ``local``
(filesystem, used by tests and dev without Docker). Nothing outside this module may
import ``boto3`` — swapping backends must stay a configuration change.

Stored objects are immutable (CLAUDE.md rule 3). There is no update operation.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path

from app.config import get_settings


class StorageError(RuntimeError):
    pass


_UNSAFE = re.compile(r"[^A-Za-z0-9._/-]")


def sanitize_filename(filename: str) -> str:
    """Reduce a client-supplied filename to something safe to use inside a key.

    The original name is always preserved verbatim in ``documents.original_filename``;
    this only affects the storage key.

    Stem and extension are sanitised separately so a fully non-Latin name — an Arabic
    filename reduces to nothing usable — still keeps its extension, which matters when
    someone is looking through the bucket by hand.
    """
    name = Path(filename or "").name  # strip any directory component
    suffix = Path(name).suffix
    stem = name[: len(name) - len(suffix)] if suffix else name

    # Strip separators too, so a name made entirely of non-Latin characters does not
    # collapse to a bare "-" or "_".
    safe_stem = _UNSAFE.sub("_", stem).strip("._-") or "document"
    safe_suffix = _UNSAFE.sub("_", suffix).strip("_")
    if safe_suffix in {"", "."}:
        safe_suffix = ""

    return safe_stem[:150] + safe_suffix[:30]


def build_storage_key(
    *, organization_id, case_id, document_id, filename: str
) -> str:
    return (
        f"orgs/{organization_id}/cases/{case_id}/documents/"
        f"{document_id}/{sanitize_filename(filename)}"
    )


class StorageBackend(ABC):
    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str) -> None: ...

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def healthy(self) -> bool: ...

    @property
    @abstractmethod
    def name(self) -> str: ...


class LocalStorage(StorageBackend):
    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def name(self) -> str:
        return "local"

    def _path(self, key: str) -> Path:
        candidate = (self._root / key).resolve()
        # Refuse any key that escapes the root, however it was constructed.
        if not candidate.is_relative_to(self._root):
            raise StorageError("storage key escapes root directory")
        return candidate

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise StorageError(f"object not found: {key}")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.is_file():
            path.unlink()

    def healthy(self) -> bool:
        return self._root.is_dir()


class S3Storage(StorageBackend):
    def __init__(self) -> None:
        import boto3  # imported lazily so the local backend needs no AWS deps

        settings = get_settings()
        self._bucket = settings.s3_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
        )
        self._ensure_bucket()

    @property
    def name(self) -> str:
        return "s3"

    def _ensure_bucket(self) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            self._client.head_bucket(Bucket=self._bucket)
        except (ClientError, BotoCoreError):
            try:
                self._client.create_bucket(Bucket=self._bucket)
            except (ClientError, BotoCoreError):
                # Leave it to healthy() to report; the API should still start so
                # /health/ready can explain what is wrong.
                pass

    def put(self, key: str, data: bytes, content_type: str) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            self._client.put_object(
                Bucket=self._bucket, Key=key, Body=data, ContentType=content_type
            )
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"failed to store object: {exc}") from exc

    def get(self, key: str) -> bytes:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
            return response["Body"].read()
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"object not found: {key}") from exc

    def delete(self, key: str) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except (ClientError, BotoCoreError) as exc:
            raise StorageError(f"failed to delete object: {exc}") from exc

    def healthy(self) -> bool:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            self._client.head_bucket(Bucket=self._bucket)
            return True
        except (ClientError, BotoCoreError):
            return False


@lru_cache
def get_storage() -> StorageBackend:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3Storage()
    return LocalStorage(settings.local_storage_dir)
