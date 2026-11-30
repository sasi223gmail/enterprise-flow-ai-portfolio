"""Local filesystem implementation of document storage."""

import hashlib
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import BinaryIO

from enterprise_flow_ai_api.storage.base import StoredObject


class LocalFilesystemStorage:
    """Store document objects in a local development directory."""

    _STORAGE_KEY_PATTERN = re.compile(r"^[a-f0-9]{32}$")
    _CHUNK_SIZE = 1024 * 1024

    def __init__(self, root: Path) -> None:
        """Initialize storage using the supplied root directory."""
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.root = self.root.resolve(strict=True)

        if not self.root.is_dir():
            raise NotADirectoryError("Storage root must be a directory")

    def _object_path(self, storage_key: str) -> Path:
        """Validate a storage key and return its object path."""
        if not isinstance(storage_key, str):
            raise TypeError("Storage key must be a string")

        if not self._STORAGE_KEY_PATTERN.fullmatch(storage_key):
            raise ValueError("Invalid storage key")

        return self.root / storage_key

    def put(
        self,
        storage_key: str,
        content: BinaryIO,
    ) -> StoredObject:
        """Store a binary stream without overwriting an existing object."""
        destination = self._object_path(storage_key)

        digest = hashlib.sha256()
        size_bytes = 0
        temporary_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=".upload-",
                dir=self.root,
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)

                while True:
                    chunk = content.read(self._CHUNK_SIZE)

                    if not chunk:
                        break

                    if not isinstance(chunk, bytes):
                        raise TypeError("Content stream must return bytes")

                    temporary_file.write(chunk)
                    digest.update(chunk)
                    size_bytes += len(chunk)

                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            # Atomic creation: fails if destination already exists.
            # Both paths are on the same filesystem.
            os.link(temporary_path, destination)

            return StoredObject(
                storage_key=storage_key,
                size_bytes=size_bytes,
                sha256=digest.hexdigest(),
            )

        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def open(self, storage_key: str) -> BinaryIO:
        """Open a stored object for binary reading."""
        object_path = self._object_path(storage_key)

        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        file_descriptor = os.open(object_path, flags)

        try:
            file_info = os.fstat(file_descriptor)

            if not stat.S_ISREG(file_info.st_mode):
                raise ValueError("Stored object must be a regular file")

            return os.fdopen(file_descriptor, "rb")

        except Exception:
            os.close(file_descriptor)
            raise

    def exists(self, storage_key: str) -> bool:
        """Check whether a regular stored object exists."""
        object_path = self._object_path(storage_key)

        try:
            file_info = object_path.lstat()
        except FileNotFoundError:
            return False

        return stat.S_ISREG(file_info.st_mode)

    def delete(self, storage_key: str) -> bool:
        """Delete an object, returning False when it does not exist."""
        object_path = self._object_path(storage_key)

        try:
            object_path.unlink()
            return True
        except FileNotFoundError:
            return False
