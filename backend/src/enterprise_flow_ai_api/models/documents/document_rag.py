
"""Versioned RAG chunk and retrieval-governance models."""

from __future__ import annotations

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class DocumentChunkSet(Base):
    """Chunk-generation result for one exact document version and extraction."""

    __tablename__ = "document_chunk_sets"
    __table_args__ = (
        CheckConstraint(
            "scope_code = 'MQT_QUALITY'",
            name="scope_code_valid",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'PROCESSING', 'CHUNKED', 'FAILED', 'CANCELLED')",
            name="status_valid",
        ),
        CheckConstraint("chunk_count >= 0", name="chunk_count_nonnegative"),
        CheckConstraint(
            "embedding_dimensions IS NULL OR embedding_dimensions > 0",
            name="embedding_dimensions_positive",
        ),
        CheckConstraint(
            "embedding_task_type IS NULL OR "
            "embedding_task_type = 'RETRIEVAL_DOCUMENT'",
            name="embedding_task_type_valid",
        ),
                CheckConstraint(
            "embedding_status IN ('PENDING', 'PROCESSING', 'EMBEDDED', 'FAILED')",
            name="embedding_status_valid",
        ),
        CheckConstraint(
            "embedding_attempt_count >= 0",
            name="embedding_attempt_count_nonnegative",
        ),
        CheckConstraint(
            "(embedding_status = 'PROCESSING' "
            "AND embedding_claim_token IS NOT NULL "
            "AND embedding_lease_expires_at IS NOT NULL "
            "AND embedding_started_at IS NOT NULL) "
            "OR "
            "(embedding_status != 'PROCESSING' "
            "AND embedding_claim_token IS NULL "
            "AND embedding_lease_expires_at IS NULL)",
            name="embedding_claim_consistent",
        ),
        CheckConstraint(
            "(embedding_status != 'EMBEDDED') OR "
            "(embedding_completed_at IS NOT NULL "
            "AND embedding_provider IS NOT NULL "
            "AND embedding_model IS NOT NULL "
            "AND embedding_dimensions = 768 "
            "AND embedding_task_type = 'RETRIEVAL_DOCUMENT')",
            name="embedding_completed_consistent",
        ),
        CheckConstraint(
            "(embedding_status != 'FAILED') OR "
            "(embedding_completed_at IS NOT NULL "
            "AND embedding_error_code IS NOT NULL)",
            name="embedding_failed_consistent",
        ),
        CheckConstraint(
            "(status != 'CHUNKED') OR "
            "(completed_at IS NOT NULL AND chunk_count > 0)",
            name="chunked_state_consistent",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["platform.organizations.id"],
            name="fk_document_chunk_sets_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id"],
            [
                "documents.documents.organization_id",
                "documents.documents.id",
            ],
            name="fk_document_chunk_sets_document",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id", "document_version_id"],
            [
                "documents.document_versions.organization_id",
                "documents.document_versions.document_id",
                "documents.document_versions.id",
            ],
            name="fk_document_chunk_sets_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_version_id", "extraction_id"],
            [
                "documents.document_extractions.organization_id",
                "documents.document_extractions.document_version_id",
                "documents.document_extractions.id",
            ],
            name="fk_document_chunk_sets_extraction",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id", "facility_id"],
            [
                "documents.documents.organization_id",
                "documents.documents.id",
                "documents.documents.facility_id",
            ],
            name="fk_document_chunk_sets_document_facility",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "document_id",
            "document_version_id",
            "id",
        ),
        UniqueConstraint("organization_id", "idempotency_key"),
        Index(
            "ix_document_chunk_sets_org_version_status",
            "organization_id",
            "document_version_id",
            "status",
        ),
        {"schema": "documents"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    extraction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )

    scope_code: Mapped[str] = mapped_column(
        String(30), nullable=False, default="MQT_QUALITY",
        server_default=text("'MQT_QUALITY'"),
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING",
        server_default=text("'PENDING'"),
    )
    chunking_strategy: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    chunking_version: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    embedding_provider: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    embedding_model: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )
    embedding_dimensions: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    embedding_task_type: Mapped[str | None] = mapped_column(
        String(40), nullable=True
    )

    embedding_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )
    embedding_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    embedding_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    embedding_error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    embedding_error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    embedding_attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    embedding_claim_token: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    embedding_lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    chunk_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    request_fingerprint: Mapped[str] = mapped_column(
        String(64), nullable=False
    )
    error_code: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    processing_metadata: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DocumentChunk(Base):
    """Immutable extracted text chunk with source provenance."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint("chunk_ordinal >= 0", name="chunk_ordinal_nonnegative"),
        CheckConstraint(
            "length(content_sha256) = 64",
            name="content_sha256_length",
        ),
        CheckConstraint(
            "page_start IS NULL OR page_start > 0",
            name="page_start_positive",
        ),
        CheckConstraint(
            "page_end IS NULL OR page_end > 0",
            name="page_end_positive",
        ),
        CheckConstraint(
            "page_start IS NULL OR page_end IS NULL OR page_end >= page_start",
            name="page_range_valid",
        ),
        ForeignKeyConstraint(
            ["organization_id", "chunk_set_id"],
            [
                "documents.document_chunk_sets.organization_id",
                "documents.document_chunk_sets.id",
            ],
            name="fk_document_chunks_chunk_set",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id", "chunk_set_id", "chunk_ordinal"
        ),
        Index(
            "ix_document_chunks_org_chunk_set",
            "organization_id",
            "chunk_set_id",
        ),
        {"schema": "documents"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    chunk_set_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    chunk_ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)

    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(768), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DocumentRetrievalDecision(Base):
    """Append-only approval or revocation decision for one exact chunk set.

    Application services must never update or delete decision records.
    A new decision event supersedes the previous effective decision.
    """

    __tablename__ = "document_retrieval_decisions"
    __table_args__ = (
        CheckConstraint(
            "decision_type IN ('APPROVED', 'REVOKED')",
            name="decision_type_valid",
        ),
        CheckConstraint(
            "decision_sequence > 0",
            name="decision_sequence_positive",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "document_id",
                "document_version_id",
                "chunk_set_id",
            ],
            [
                "documents.document_chunk_sets.organization_id",
                "documents.document_chunk_sets.document_id",
                "documents.document_chunk_sets.document_version_id",
                "documents.document_chunk_sets.id",
            ],
            name="fk_document_retrieval_decisions_chunk_set",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "decided_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_document_retrieval_decisions_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id", "chunk_set_id", "decision_sequence"
        ),
        Index(
            "ix_document_retrieval_decisions_org_chunk_set",
            "organization_id",
            "chunk_set_id",
            "decision_sequence",
        ),
        {"schema": "documents"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    chunk_set_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )

    decision_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    decision_type: Mapped[str] = mapped_column(String(20), nullable=False)
    decided_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
