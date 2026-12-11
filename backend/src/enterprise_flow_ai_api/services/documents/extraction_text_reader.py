"""Provider-neutral reader for normalized extraction artifacts."""

from typing import BinaryIO, Protocol
from uuid import UUID

from pydantic import ValidationError

from enterprise_flow_ai_api.services.documents.extraction_artifact import (
    ExtractionArtifact,
)
from enterprise_flow_ai_api.storage import DocumentStorage


class ExtractionRecord(Protocol):
    """Minimum extraction metadata required by the reader."""

    organization_id: UUID
    document_id: UUID
    document_version_id: UUID
    id: UUID
    status: str
    extracted_text_storage_key: str | None


class ExtractionTextReader(Protocol):
    """Contract for reading normalized extraction text."""

    def read(
        self,
        extraction: ExtractionRecord,
    ) -> ExtractionArtifact:
        """Read and validate the exact extraction artifact."""
        ...


class StorageExtractionTextReader:
    """Read normalized extraction artifacts from document storage."""

    def __init__(self, storage: DocumentStorage) -> None:
        self._storage = storage

    def read(
        self,
        extraction: ExtractionRecord,
    ) -> ExtractionArtifact:
        """Load and validate an extraction artifact."""

        if extraction.status != "SUCCEEDED":
            raise ValueError(
                "Only successful document extractions can be read"
            )

        storage_key = extraction.extracted_text_storage_key

        if not storage_key:
            raise ValueError(
                "Successful extraction has no extracted text storage key"
            )

        with self._storage.open(storage_key) as artifact_file:
            artifact_bytes = self._read_bytes(artifact_file)

        try:
            artifact = ExtractionArtifact.model_validate_json(
                artifact_bytes
            )
        except ValidationError as exc:
            raise ValueError(
                "Stored extraction artifact has an invalid schema"
            ) from exc

        artifact.verify_identity(
            organization_id=extraction.organization_id,
            document_id=extraction.document_id,
            document_version_id=extraction.document_version_id,
            extraction_id=extraction.id,
        )

        artifact.verify_content_hash()

        return artifact

    @staticmethod
    def _read_bytes(stream: BinaryIO) -> bytes:
        """Read a binary artifact and reject invalid storage responses."""

        content = stream.read()

        if not isinstance(content, bytes):
            raise TypeError(
                "Extraction artifact storage must return binary content"
            )

        if not content:
            raise ValueError("Extraction artifact is empty")

        return content
