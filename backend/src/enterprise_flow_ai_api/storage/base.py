"""Provider-neutral document storage contract."""

from dataclasses import dataclass
from typing import BinaryIO, Protocol


@dataclass(frozen=True, slots=True)
class StoredObject:
    """Metadata returned after a document object is stored."""

    storage_key: str
    size_bytes: int
    sha256: str


class DocumentStorage(Protocol):
    """Contract implemented by document storage providers."""

    def put(
        self,
        storage_key: str,
        content: BinaryIO,
    ) -> StoredObject:
        """Store a binary stream under an opaque storage key.

        Implementations must not silently overwrite an existing object.
        """
        ...

    def open(self, storage_key: str) -> BinaryIO:
        """Open a stored object for binary reading.

        The caller is responsible for closing the returned stream.
        """
        ...

    def exists(self, storage_key: str) -> bool:
        """Return whether the specified object exists."""
        ...

    def delete(self, storage_key: str) -> bool:
        """Delete an object; return False if it does not exist."""
        ...
