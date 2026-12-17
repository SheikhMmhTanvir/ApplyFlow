"""Pluggable file storage for uploaded CVs.

* ``local`` (default): files under ``STORAGE_DIR``. Fine for Docker with a volume; on free
  hosts without a persistent disk (Render free) uploaded files vanish on every restart.
* ``s3``: any S3-compatible bucket - Cloudflare R2 (10 GB free, no egress fees), Backblaze B2,
  AWS S3 or MinIO. Set ``STORAGE_BACKEND=s3`` and the ``S3_*`` variables.

Keys look like ``resumes/<random>.pdf``; they never contain user-supplied text.
"""

from __future__ import annotations

import os
import re
import tempfile
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError, ValidationAppError

_KEY_RE = re.compile(r"^[a-z]+/[A-Za-z0-9._-]{1,200}$")


def _check_key(key: str) -> str:
    if not _KEY_RE.match(key) or ".." in key:
        raise ValidationAppError("Invalid storage key")
    return key


class Storage(ABC):
    name = "base"

    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None: ...

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @contextmanager
    def local_path(self, key: str) -> Iterator[Path]:
        """A filesystem path holding the object (a temporary copy for remote backends)."""
        data = self.get(key)
        suffix = Path(key).suffix
        fd, name = tempfile.mkstemp(suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            yield Path(name)
        finally:
            Path(name).unlink(missing_ok=True)


class LocalStorage(Storage):
    name = "local"

    def __init__(self, root: Path):
        self.root = root

    def _path(self, key: str) -> Path:
        path = (self.root / _check_key(key)).resolve()
        if self.root.resolve() not in path.parents:
            raise ValidationAppError("Invalid storage key")
        return path

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fh:
            fh.write(data)
        os.chmod(path, 0o600)

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise NotFoundError("Stored file not found (it may have been lost if the server has no persistent disk)")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    @contextmanager
    def local_path(self, key: str) -> Iterator[Path]:
        path = self._path(key)
        if not path.exists():
            raise NotFoundError("Stored file not found (it may have been lost if the server has no persistent disk)")
        yield path


class S3Storage(Storage):
    name = "s3"

    def __init__(self, settings: Settings, client: Any | None = None):
        self.bucket = settings.S3_BUCKET
        self.prefix = settings.S3_PREFIX
        if client is None:
            import boto3  # imported lazily: only needed when the S3 backend is used
            from botocore.config import Config

            client = boto3.client(
                "s3",
                endpoint_url=settings.S3_ENDPOINT_URL or None,
                region_name=settings.S3_REGION or None,
                aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
                aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY.get_secret_value() or None,
                config=Config(signature_version="s3v4", retries={"max_attempts": 3}, connect_timeout=10, read_timeout=30),
            )
        self.client = client

    def _key(self, key: str) -> str:
        return f"{self.prefix}{_check_key(key)}"

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self.client.put_object(Bucket=self.bucket, Key=self._key(key), Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=self._key(key))
        except Exception as exc:  # botocore ClientError (NoSuchKey) and friends
            raise NotFoundError("Stored file not found") from exc
        body: bytes = obj["Body"].read()
        return body

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._key(key))

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(key))
        except Exception:  # noqa: BLE001
            return False
        return True


@lru_cache
def _build(backend: str, root: str) -> Storage:
    s = get_settings()
    if backend == "s3":
        if not s.S3_BUCKET:
            raise RuntimeError("STORAGE_BACKEND=s3 needs S3_BUCKET (and S3_ENDPOINT_URL / keys for R2 or B2)")
        return S3Storage(s)
    return LocalStorage(Path(root))


def get_storage() -> Storage:
    s = get_settings()
    return _build(s.STORAGE_BACKEND, str(s.STORAGE_DIR))


def resume_key(stored_filename: str) -> str:
    return _check_key(f"resumes/{stored_filename}")
