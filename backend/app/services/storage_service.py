"""Object storage abstraction: local disk for development, any S3-compatible store (AWS S3, MinIO) in production."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Protocol

from app.core.config import settings


class Storage(Protocol):
    def save(self, data: bytes, filename: str, prefix: str) -> str: ...
    def load(self, key: str) -> bytes: ...


def _make_key(filename: str, prefix: str) -> str:
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in Path(filename).name)[-120:]
    return f"{prefix}/{uuid.uuid4().hex}_{safe}"


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("Invalid storage key")
        return path

    def save(self, data: bytes, filename: str, prefix: str) -> str:
        key = _make_key(filename, prefix)
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def load(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class S3Storage:
    def __init__(self):
        import boto3  # imported lazily so boto3 is only needed when S3 is used

        self.bucket = settings.S3_BUCKET
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
        )

    def save(self, data: bytes, filename: str, prefix: str) -> str:
        key = _make_key(filename, prefix)
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return key

    def load(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = S3Storage() if settings.STORAGE_BACKEND == "s3" else LocalStorage(settings.LOCAL_STORAGE_DIR)
    return _storage
