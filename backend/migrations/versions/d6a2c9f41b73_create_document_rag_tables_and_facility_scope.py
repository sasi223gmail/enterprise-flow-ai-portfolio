
"""Create document RAG tables and facility scope.

Revision ID: d6a2c9f41b73
Revises: b31f9a6d2e40
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d6a2c9f41b73"
down_revision: str | Sequence[str] | None = "b31f9a6d2e40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create versioned document chunking and retrieval governance tables."""

    # Required by the facility-scoped composite foreign key.
    op.create_unique_constraint(
        "uq_documents_org_id_facility",
        "documents",
        ["organization_id", "id", "facility_id"],
        schema="documents",
    )

    op.create_table(
        "document_chunk_sets",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("facility_id", sa.Uuid(), nullable=True),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("extraction_id", sa.Uuid(), nullable=False),
        sa.Column(
            "scope_code",
            sa.String(length=30),
            server_default=sa.text("'MQT_QUALITY'"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),
        sa.Column("chunking_strategy", sa.String(length=100), nullable=False),
        sa.Column("chunking_version", sa.String(length=50), nullable=False),
        sa.Column("embedding_provider", sa.String(length=100), nullable=True),
        sa.Column("embedding_model", sa.String(length=150), nullable=True),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column("embedding_task_type", sa.String(length=40), nullable=True),
        sa.Column(
            "chunk_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("processing_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "scope_code = 'MQT_QUALITY'",
            name=op.f("ck_document_chunk_sets_scope_code_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'PROCESSING', 'CHUNKED', 'FAILED', 'CANCELLED')",
            name=op.f("ck_document_chunk_sets_status_valid"),
        ),
        sa.CheckConstraint(
            "chunk_count >= 0",
            name=op.f("ck_document_chunk_sets_chunk_count_nonnegative"),
        ),
        sa.CheckConstraint(
            "embedding_dimensions IS NULL OR embedding_dimensions > 0",
            name=op.f("ck_document_chunk_sets_embedding_dimensions_positive"),
        ),
        sa.CheckConstraint(
            "embedding_task_type IS NULL OR "
            "embedding_task_type = 'RETRIEVAL_DOCUMENT'",
            name=op.f("ck_document_chunk_sets_embedding_task_type_valid"),
        ),
        sa.CheckConstraint(
            "(status != 'CHUNKED') OR "
            "(completed_at IS NOT NULL AND chunk_count > 0)",
            name=op.f("ck_document_chunk_sets_chunked_state_consistent"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["platform.organizations.id"],
            name="fk_document_chunk_sets_organization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id"],
            [
                "documents.documents.organization_id",
                "documents.documents.id",
            ],
            name="fk_document_chunk_sets_document",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id", "document_version_id"],
            [
                "documents.document_versions.organization_id",
                "documents.document_versions.document_id",
                "documents.document_versions.id",
            ],
            name="fk_document_chunk_sets_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_version_id", "extraction_id"],
            [
                "documents.document_extractions.organization_id",
                "documents.document_extractions.document_version_id",
                "documents.document_extractions.id",
            ],
            name="fk_document_chunk_sets_extraction",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id", "facility_id"],
            [
                "documents.documents.organization_id",
                "documents.documents.id",
                "documents.documents.facility_id",
            ],
            name="fk_document_chunk_sets_document_facility",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_document_chunk_sets"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "id",
            name=op.f("uq_document_chunk_sets_organization_id_id"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "document_id",
            "document_version_id",
            "id",
            name=op.f(
                "uq_document_chunk_sets_organization_id_document_id_"
                "document_version_id_id"
            ),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name=op.f(
                "uq_document_chunk_sets_organization_id_idempotency_key"
            ),
        ),
        schema="documents",
    )

    op.create_index(
        "ix_document_chunk_sets_org_version_status",
        "document_chunk_sets",
        ["organization_id", "document_version_id", "status"],
        unique=False,
        schema="documents",
    )

    op.create_table(
        "document_chunks",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_set_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=True),
        sa.Column("page_end", sa.Integer(), nullable=True),
        sa.Column("section_path", sa.Text(), nullable=True),
        sa.Column("source_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "chunk_ordinal >= 0",
            name=op.f("ck_document_chunks_chunk_ordinal_nonnegative"),
        ),
        sa.CheckConstraint(
            "length(content_sha256) = 64",
            name=op.f("ck_document_chunks_content_sha256_length"),
        ),
        sa.CheckConstraint(
            "page_start IS NULL OR page_start > 0",
            name=op.f("ck_document_chunks_page_start_positive"),
        ),
        sa.CheckConstraint(
            "page_end IS NULL OR page_end > 0",
            name=op.f("ck_document_chunks_page_end_positive"),
        ),
        sa.CheckConstraint(
            "page_start IS NULL OR page_end IS NULL OR page_end >= page_start",
            name=op.f("ck_document_chunks_page_range_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "chunk_set_id"],
            [
                "documents.document_chunk_sets.organization_id",
                "documents.document_chunk_sets.id",
            ],
            name="fk_document_chunks_chunk_set",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_document_chunks"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "id",
            name=op.f("uq_document_chunks_organization_id_id"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "chunk_set_id",
            "chunk_ordinal",
            name=op.f(
                "uq_document_chunks_organization_id_chunk_set_id_chunk_ordinal"
            ),
        ),
        schema="documents",
    )

    op.create_index(
        "ix_document_chunks_org_chunk_set",
        "document_chunks",
        ["organization_id", "chunk_set_id"],
        unique=False,
        schema="documents",
    )

    op.create_table(
        "document_retrieval_decisions",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_set_id", sa.Uuid(), nullable=False),
        sa.Column("decision_sequence", sa.Integer(), nullable=False),
        sa.Column("decision_type", sa.String(length=20), nullable=False),
        sa.Column("decided_by_membership_id", sa.Uuid(), nullable=False),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "decision_type IN ('APPROVED', 'REVOKED')",
            name=op.f("ck_document_retrieval_decisions_decision_type_valid"),
        ),
        sa.CheckConstraint(
            "decision_sequence > 0",
            name=op.f(
                "ck_document_retrieval_decisions_decision_sequence_positive"
            ),
        ),
        sa.ForeignKeyConstraint(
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
        sa.ForeignKeyConstraint(
            ["organization_id", "decided_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_document_retrieval_decisions_membership",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_document_retrieval_decisions"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "id",
            name=op.f("uq_document_retrieval_decisions_organization_id_id"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "chunk_set_id",
            "decision_sequence",
            name=op.f(
                "uq_document_retrieval_decisions_organization_id_"
                "chunk_set_id_decision_sequence"
            ),
        ),
        schema="documents",
    )

    op.create_index(
        "ix_document_retrieval_decisions_org_chunk_set",
        "document_retrieval_decisions",
        ["organization_id", "chunk_set_id", "decision_sequence"],
        unique=False,
        schema="documents",
    )


def downgrade() -> None:
    """Remove RAG tables and the facility-scope unique key."""

    op.drop_index(
        "ix_document_retrieval_decisions_org_chunk_set",
        table_name="document_retrieval_decisions",
        schema="documents",
    )
    op.drop_table(
        "document_retrieval_decisions",
        schema="documents",
    )

    op.drop_index(
        "ix_document_chunks_org_chunk_set",
        table_name="document_chunks",
        schema="documents",
    )
    op.drop_table(
        "document_chunks",
        schema="documents",
    )

    op.drop_index(
        "ix_document_chunk_sets_org_version_status",
        table_name="document_chunk_sets",
        schema="documents",
    )
    op.drop_table(
        "document_chunk_sets",
        schema="documents",
    )

    op.drop_constraint(
        "uq_documents_org_id_facility",
        "documents",
        schema="documents",
        type_="unique",
    )
