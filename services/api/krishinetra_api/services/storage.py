"""Private image storage abstraction and safe local filesystem backend."""

from __future__ import annotations

import os
import re
import secrets
from pathlib import Path, PurePosixPath
from typing import Protocol, runtime_checkable
from uuid import UUID

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class StorageError(RuntimeError):
    """Base error for private image storage failures."""


class InvalidStorageKey(StorageError):
    """Raised when a storage key violates path-traversal or format constraints."""


class StoredObjectNotFound(StorageError):
    """Raised when a requested storage key does not exist."""


class StorageCollisionError(StorageError):
    """Raised when a storage key already exists and cannot be overwritten."""


def validate_storage_key(key: str) -> PurePosixPath:
    """Validate and normalize a relative POSIX storage key without path traversal."""
    if not isinstance(key, str) or not key or "\x00" in key:
        raise InvalidStorageKey("Invalid storage key.")
    if key.startswith("/") or "\\" in key or ":" in key:
        raise InvalidStorageKey("Invalid storage key.")
    parts = key.split("/")
    if any(part in ("", ".", "..") or not _SAFE_SEGMENT_RE.fullmatch(part) for part in parts):
        raise InvalidStorageKey("Invalid storage key.")
    return PurePosixPath(*parts)


def generate_report_image_key(report_id: UUID, extension: str) -> str:
    """Generate a non-guessable, server-owned storage key for a report image."""
    clean_ext = extension.lower().lstrip(".")
    if clean_ext not in {"jpg", "png", "webp"}:
        raise InvalidStorageKey("Unsupported image extension.")
    return f"reports/{report_id}/{secrets.token_hex(16)}.{clean_ext}"


@runtime_checkable
class ImageStorage(Protocol):
    """Storage backend contract for private farmer report images."""

    def put_bytes(self, *, key: str, data: bytes) -> None: ...

    def get_bytes(self, *, key: str) -> bytes: ...

    def delete(self, *, key: str) -> None: ...


class LocalImageStorage:
    """Private local-filesystem storage rooted outside any publicly served directory."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    @property
    def root(self) -> Path:
        return self._root

    def _resolve_target(self, key: str) -> Path:
        safe_rel = validate_storage_key(key)
        target = (self._root / Path(*safe_rel.parts)).resolve()
        if target == self._root or not target.is_relative_to(self._root):
            raise InvalidStorageKey("Storage target escaped root directory.")
        return target

    def put_bytes(self, *, key: str, data: bytes) -> None:
        target = self._resolve_target(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Ensure parent directories stay inside root (guard against symlinked subdirs).
        if not target.parent.resolve().is_relative_to(self._root):
            raise InvalidStorageKey("Storage parent escaped root directory.")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        try:
            fd = os.open(target, flags, 0o600)
        except FileExistsError:
            raise StorageCollisionError("Storage key already exists.") from None
        except OSError as exc:
            raise StorageError("Unable to store uploaded image.") from exc

        written = False
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            written = True
        except OSError as exc:
            raise StorageError("Unable to write uploaded image.") from exc
        finally:
            if not written:
                target.unlink(missing_ok=True)

    def get_bytes(self, *, key: str) -> bytes:
        target = self._resolve_target(key)
        try:
            if target.is_symlink() or not target.is_file():
                raise StoredObjectNotFound("Stored image not found.")
            return target.read_bytes()
        except StoredObjectNotFound:
            raise
        except OSError as exc:
            raise StorageError("Unable to read stored image.") from exc

    def delete(self, *, key: str) -> None:
        target = self._resolve_target(key)
        try:
            target.unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError("Unable to delete stored image.") from exc
