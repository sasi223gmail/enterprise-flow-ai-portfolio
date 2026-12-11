"""Tests for deterministic page-based document chunking."""

from uuid import uuid4

import pytest

from enterprise_flow_ai_api.services.documents.document_chunker import (
    ChunkingConfig,
    chunk_extraction_artifact,
)
from enterprise_flow_ai_api.services.documents.extraction_artifact import (
    ExtractionArtifact,
    ExtractionPage,
    ExtractionSection,
)


def make_artifact(
    pages: tuple[ExtractionPage, ...],
) -> ExtractionArtifact:
    return ExtractionArtifact(
        schema_version="1.0",
        organization_id=uuid4(),
        document_id=uuid4(),
        document_version_id=uuid4(),
        extraction_id=uuid4(),
        content_sha256=ExtractionArtifact.calculate_content_sha256(pages),
        pages=pages,
    )


def test_short_page_produces_one_chunk():
    artifact = make_artifact(
        (ExtractionPage(page_number=1, text="Quality specification"),)
    )

    chunks = chunk_extraction_artifact(artifact)

    assert len(chunks) == 1
    assert chunks[0].chunk_ordinal == 0
    assert chunks[0].content == "Quality specification"
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 1


def test_long_page_uses_configured_overlap():
    artifact = make_artifact(
        (ExtractionPage(page_number=1, text="A" * 25),)
    )
    config = ChunkingConfig(target_size=10, overlap=2)

    chunks = chunk_extraction_artifact(artifact, config=config)

    assert [len(chunk.content) for chunk in chunks] == [10, 10, 9]
    assert chunks[0].content[-2:] == chunks[1].content[:2]
    assert chunks[1].content[-2:] == chunks[2].content[:2]


def test_chunks_never_cross_page_boundaries():
    artifact = make_artifact(
        (
            ExtractionPage(page_number=1, text="A" * 12),
            ExtractionPage(page_number=2, text="B" * 12),
        )
    )
    config = ChunkingConfig(target_size=10, overlap=2)

    chunks = chunk_extraction_artifact(artifact, config=config)

    assert [chunk.chunk_ordinal for chunk in chunks] == [0, 1, 2, 3]
    assert [chunk.page_start for chunk in chunks] == [1, 1, 2, 2]
    assert all(chunk.page_start == chunk.page_end for chunk in chunks)
    assert set(chunks[0].content) == {"A"}
    assert set(chunks[1].content) == {"A"}
    assert set(chunks[2].content) == {"B"}
    assert set(chunks[3].content) == {"B"}


def test_single_section_is_preserved_as_provenance():
    artifact = make_artifact(
        (
            ExtractionPage(
                page_number=1,
                text="Product specification text",
                sections=(
                    ExtractionSection(
                        section_path="Physical Properties",
                        text="Viscosity requirement",
                    ),
                ),
            ),
        )
    )

    chunks = chunk_extraction_artifact(artifact)

    assert chunks[0].section_path == "Physical Properties"


def test_multiple_sections_do_not_guess_provenance():
    artifact = make_artifact(
        (
            ExtractionPage(
                page_number=1,
                text="Product specification text",
                sections=(
                    ExtractionSection(
                        section_path="Physical Properties",
                        text="Viscosity requirement",
                    ),
                    ExtractionSection(
                        section_path="Chemical Properties",
                        text="Moisture requirement",
                    ),
                ),
            ),
        )
    )

    chunks = chunk_extraction_artifact(artifact)

    assert chunks[0].section_path is None


def test_chunk_hash_is_sha256_of_exact_content():
    artifact = make_artifact(
        (ExtractionPage(page_number=1, text="Quality evidence"),)
    )

    chunks = chunk_extraction_artifact(artifact)

    import hashlib

    expected = hashlib.sha256(
        b"Quality evidence"
    ).hexdigest()

    assert chunks[0].content_sha256 == expected


def test_chunk_generation_is_deterministic():
    artifact = make_artifact(
        (ExtractionPage(page_number=1, text="A" * 25),)
    )
    config = ChunkingConfig(target_size=10, overlap=2)

    first = chunk_extraction_artifact(artifact, config=config)
    second = chunk_extraction_artifact(artifact, config=config)

    assert first == second


def test_pages_are_processed_in_page_number_order():
    artifact = make_artifact(
        (
            ExtractionPage(page_number=2, text="Second page"),
            ExtractionPage(page_number=1, text="First page"),
        )
    )

    chunks = chunk_extraction_artifact(artifact)

    assert [chunk.content for chunk in chunks] == [
        "First page",
        "Second page",
    ]


def test_duplicate_page_numbers_are_rejected():
    artifact = make_artifact(
        (
            ExtractionPage(page_number=1, text="First"),
            ExtractionPage(page_number=1, text="Duplicate"),
        )
    )

    with pytest.raises(ValueError, match="duplicate page numbers"):
        chunk_extraction_artifact(artifact)


@pytest.mark.parametrize(
    ("target_size", "overlap"),
    [
        (0, 0),
        (-1, 0),
        (10, -1),
        (10, 10),
        (10, 11),
    ],
)
def test_invalid_chunking_configuration_is_rejected(
    target_size: int,
    overlap: int,
):
    with pytest.raises(ValueError):
        ChunkingConfig(target_size=target_size, overlap=overlap)
