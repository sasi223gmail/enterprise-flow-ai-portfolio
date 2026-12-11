"""Tests for normalized extraction artifacts and their reader."""

import json
from io import BytesIO
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.services.documents.extraction_artifact import (
    ExtractionArtifact,
    ExtractionPage,
    ExtractionSection,
)
from enterprise_flow_ai_api.services.documents.extraction_text_reader import (
    StorageExtractionTextReader,
)


class FakeStorage:
    def __init__(self, content: bytes):
        self.content = content

    def open(self, storage_key: str):
        return BytesIO(self.content)


class FakeExtraction:
    def __init__(self):
        self.organization_id = uuid4()
        self.document_id = uuid4()
        self.document_version_id = uuid4()
        self.id = uuid4()
        self.status = "SUCCEEDED"
        self.extracted_text_storage_key = "a" * 32


def make_artifact(extraction: FakeExtraction) -> ExtractionArtifact:
    pages = (
        ExtractionPage(
            page_number=1,
            text="Product specification",
            sections=(
                ExtractionSection(
                    section_path="Physical Properties",
                    text="Viscosity requirement: 100",
                ),
            ),
        ),
    )

    return ExtractionArtifact(
        schema_version="1.0",
        organization_id=extraction.organization_id,
        document_id=extraction.document_id,
        document_version_id=extraction.document_version_id,
        extraction_id=extraction.id,
        content_sha256=ExtractionArtifact.calculate_content_sha256(pages),
        pages=pages,
    )


def test_reader_accepts_valid_artifact():
    extraction = FakeExtraction()
    artifact = make_artifact(extraction)

    storage = FakeStorage(
        artifact.model_dump_json().encode("utf-8")
    )

    result = StorageExtractionTextReader(storage).read(extraction)

    assert result == artifact
    assert result.pages[0].page_number == 1


def test_reader_rejects_unsuccessful_extraction():
    extraction = FakeExtraction()
    extraction.status = "FAILED"

    reader = StorageExtractionTextReader(FakeStorage(b"{}"))

    with pytest.raises(ValueError, match="Only successful"):
        reader.read(extraction)


def test_reader_rejects_missing_storage_key():
    extraction = FakeExtraction()
    extraction.extracted_text_storage_key = None

    reader = StorageExtractionTextReader(FakeStorage(b"{}"))

    with pytest.raises(ValueError, match="no extracted text storage key"):
        reader.read(extraction)


def test_reader_rejects_empty_artifact():
    extraction = FakeExtraction()
    reader = StorageExtractionTextReader(FakeStorage(b""))

    with pytest.raises(ValueError, match="artifact is empty"):
        reader.read(extraction)


def test_reader_rejects_invalid_schema():
    extraction = FakeExtraction()
    reader = StorageExtractionTextReader(FakeStorage(b'{"invalid": true}'))

    with pytest.raises(ValueError, match="invalid schema"):
        reader.read(extraction)


def test_reader_rejects_mismatched_document_version():
    extraction = FakeExtraction()
    artifact = make_artifact(extraction)

    wrong_version = uuid4()
    artifact_data = json.loads(artifact.model_dump_json())
    artifact_data["document_version_id"] = str(wrong_version)

    reader = StorageExtractionTextReader(
        FakeStorage(json.dumps(artifact_data).encode("utf-8"))
    )

    with pytest.raises(ValueError, match="document_version_id"):
        reader.read(extraction)


def test_reader_rejects_content_hash_mismatch():
    extraction = FakeExtraction()
    artifact = make_artifact(extraction)

    artifact_data = json.loads(artifact.model_dump_json())
    artifact_data["pages"][0]["text"] = "Modified content"

    reader = StorageExtractionTextReader(
        FakeStorage(json.dumps(artifact_data).encode("utf-8"))
    )

    with pytest.raises(ValueError, match="content hash mismatch"):
        reader.read(extraction)


def test_artifact_rejects_empty_pages():
    extraction = FakeExtraction()

    with pytest.raises(ValueError):
        ExtractionArtifact(
            schema_version="1.0",
            organization_id=extraction.organization_id,
            document_id=extraction.document_id,
            document_version_id=extraction.document_version_id,
            extraction_id=extraction.id,
            content_sha256="a" * 64,
            pages=(),
        )


def test_content_hash_is_deterministic():
    page = ExtractionPage(
        page_number=1,
        text="Quality requirements",
    )

    first = ExtractionArtifact.calculate_content_sha256([page])
    second = ExtractionArtifact.calculate_content_sha256([page])

    assert first == second
