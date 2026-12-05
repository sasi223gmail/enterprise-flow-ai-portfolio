"""Tests for the local filesystem document storage adapter."""

import hashlib
import os
from io import BytesIO

import pytest

from enterprise_flow_ai_api.storage import LocalFilesystemStorage


@pytest.fixture
def storage(tmp_path):
    """Create an isolated local storage instance for each test."""
    return LocalFilesystemStorage(tmp_path / "documents")


def test_put_and_open_binary_content(storage):
    content = b"EnterpriseFlow AI document content"
    storage_key = "a" * 32

    result = storage.put(storage_key, BytesIO(content))

    assert result.storage_key == storage_key
    assert result.size_bytes == len(content)
    assert result.sha256 == hashlib.sha256(content).hexdigest()

    with storage.open(storage_key) as stored_file:
        assert stored_file.read() == content


def test_put_empty_content(storage):
    storage_key = "b" * 32

    result = storage.put(storage_key, BytesIO(b""))

    assert result.size_bytes == 0
    assert result.sha256 == hashlib.sha256(b"").hexdigest()

    with storage.open(storage_key) as stored_file:
        assert stored_file.read() == b""


def test_duplicate_storage_key_is_rejected(storage):
    storage_key = "c" * 32

    storage.put(storage_key, BytesIO(b"original"))

    with pytest.raises(FileExistsError):
        storage.put(storage_key, BytesIO(b"replacement"))

    with storage.open(storage_key) as stored_file:
        assert stored_file.read() == b"original"


def test_exists_returns_correct_result(storage):
    storage_key = "d" * 32

    assert storage.exists(storage_key) is False

    storage.put(storage_key, BytesIO(b"document"))

    assert storage.exists(storage_key) is True


def test_delete_removes_object(storage):
    storage_key = "e" * 32

    storage.put(storage_key, BytesIO(b"document"))

    assert storage.delete(storage_key) is True
    assert storage.exists(storage_key) is False
    assert storage.delete(storage_key) is False


@pytest.mark.parametrize(
    "invalid_key",
    [
        "../outside",
        "../../etc/passwd",
        "/absolute/path",
        "uppercase" + "A" * 23,
        "short",
        "",
    ],
)
def test_invalid_storage_keys_are_rejected(storage, invalid_key):
    with pytest.raises(ValueError, match="Invalid storage key"):
        storage.exists(invalid_key)


def test_non_string_storage_key_raises_type_error(storage):
    with pytest.raises(TypeError, match="Storage key must be a string"):
        storage.exists(None)


def test_non_bytes_stream_is_rejected_and_cleaned_up(storage, tmp_path):
    class InvalidStream:
        def read(self, size=-1):
            return "not binary data"

    storage_key = "f" * 32

    with pytest.raises(TypeError, match="Content stream must return bytes"):
        storage.put(storage_key, InvalidStream())

    assert storage.exists(storage_key) is False
    assert list(storage.root.glob(".upload-*")) == []


def test_failed_stream_write_cleans_up_temporary_file(storage):
    class FailingStream:
        def __init__(self):
            self.read_count = 0

        def read(self, size=-1):
            self.read_count += 1

            if self.read_count == 1:
                return b"partial content"

            raise OSError("Simulated stream failure")

    storage_key = "1" * 32

    with pytest.raises(OSError, match="Simulated stream failure"):
        storage.put(storage_key, FailingStream())

    assert storage.exists(storage_key) is False
    assert list(storage.root.glob(".upload-*")) == []


@pytest.mark.skipif(
    not hasattr(os, "O_NOFOLLOW"),
    reason="O_NOFOLLOW is not available on this platform",
)
def test_open_rejects_symbolic_link(storage):
    storage_key = "2" * 32
    target = storage.root / "outside-target"

    target.write_bytes(b"outside content")
    (storage.root / storage_key).symlink_to(target)

    with pytest.raises(OSError):
        storage.open(storage_key)

    assert storage.exists(storage_key) is False
