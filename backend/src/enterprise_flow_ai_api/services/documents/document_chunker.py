"""Deterministic page-based chunk generation for document RAG."""

import hashlib
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from enterprise_flow_ai_api.services.documents.extraction_artifact import (
    ExtractionArtifact,
)


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """Configuration for deterministic character-based chunking."""

    target_size: int = 3000
    overlap: int = 300
    strategy: str = "PAGE_BASED"
    version: str = "1.0"

    def __post_init__(self) -> None:
        if self.target_size <= 0:
            raise ValueError("target_size must be positive")

        if self.overlap < 0:
            raise ValueError("overlap cannot be negative")

        if self.overlap >= self.target_size:
            raise ValueError("overlap must be smaller than target_size")

        if not self.strategy.strip():
            raise ValueError("strategy must not be blank")

        if not self.version.strip():
            raise ValueError("version must not be blank")


class GeneratedChunk(BaseModel):
    """One immutable chunk with source provenance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_ordinal: int = Field(ge=0)
    content: str = Field(min_length=1)
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    page_start: int = Field(gt=0)
    page_end: int = Field(gt=0)
    section_path: str | None = None


def _content_hash(content: str) -> str:
    """Return the SHA-256 digest of the exact UTF-8 chunk content."""

    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def chunk_extraction_artifact(
    artifact: ExtractionArtifact,
    *,
    config: ChunkingConfig | None = None,
) -> tuple[GeneratedChunk, ...]:
    """Generate reproducible chunks without crossing page boundaries.

    Pages are processed in ascending page-number order. Chunk content is
    sliced deterministically by character count, with configured overlap.
    """

    settings = config or ChunkingConfig()

    page_numbers = [page.page_number for page in artifact.pages]
    if len(page_numbers) != len(set(page_numbers)):
        raise ValueError("Extraction artifact contains duplicate page numbers")

    chunks: list[GeneratedChunk] = []

    for page in sorted(artifact.pages, key=lambda item: item.page_number):
        text = page.text
        section_path = (
            page.sections[0].section_path
            if len(page.sections) == 1
            else None
        )

        start = 0

        while start < len(text):
            end = min(start + settings.target_size, len(text))
            content = text[start:end]

            chunks.append(
                GeneratedChunk(
                    chunk_ordinal=len(chunks),
                    content=content,
                    content_sha256=_content_hash(content),
                    page_start=page.page_number,
                    page_end=page.page_number,
                    section_path=section_path,
                )
            )

            if end == len(text):
                break

            start = end - settings.overlap

    return tuple(chunks)
