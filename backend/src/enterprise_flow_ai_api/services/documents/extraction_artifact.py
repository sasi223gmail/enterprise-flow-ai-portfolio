"""Canonical, versioned extraction artifact contract."""

import hashlib
import json
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ExtractionSection(BaseModel):
    """A section of extracted document text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    section_path: str = Field(min_length=1, max_length=1000)
    text: str = Field(min_length=1)

    @field_validator("section_path", "text")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Value must not be blank")
        return value


class ExtractionPage(BaseModel):
    """Extracted text and optional section provenance for one page."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    page_number: int = Field(gt=0)
    text: str
    sections: tuple[ExtractionSection, ...] = ()

    @field_validator("text")
    @classmethod
    def reject_blank_page_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Page text must not be blank")
        return value


class ExtractionArtifact(BaseModel):
    """Normalized extraction output for one exact extraction attempt."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0"]
    organization_id: UUID
    document_id: UUID
    document_version_id: UUID
    extraction_id: UUID
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    pages: tuple[ExtractionPage, ...] = Field(min_length=1)

    @classmethod
    def calculate_content_sha256(
        cls,
        pages: tuple[ExtractionPage, ...] | list[ExtractionPage],
    ) -> str:
        """Hash canonical page text and section provenance."""

        canonical_pages = [
            page.model_dump(mode="json")
            for page in pages
        ]

        canonical_content = json.dumps(
            canonical_pages,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

        return hashlib.sha256(canonical_content).hexdigest()

    def verify_content_hash(self) -> None:
        """Reject artifacts whose content does not match the declared hash."""

        actual_hash = self.calculate_content_sha256(self.pages)

        if actual_hash != self.content_sha256:
            raise ValueError("Extraction artifact content hash mismatch")

    def verify_identity(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        document_version_id: UUID,
        extraction_id: UUID,
    ) -> None:
        """Verify that the artifact belongs to the expected extraction."""

        expected = {
            "organization_id": organization_id,
            "document_id": document_id,
            "document_version_id": document_version_id,
            "extraction_id": extraction_id,
        }

        for field_name, expected_value in expected.items():
            actual_value = getattr(self, field_name)

            if actual_value != expected_value:
                raise ValueError(
                    f"Extraction artifact {field_name} does not match "
                    "the requested extraction"
                )
