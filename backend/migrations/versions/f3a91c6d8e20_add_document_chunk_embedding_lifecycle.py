"""Add the independent embedding lifecycle to document chunk sets.

Revision ID: f3a91c6d8e20
Revises: e91c4a72b603
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a91c6d8e20"
down_revision: str | Sequence[str] | None = "e91c4a72b603"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add embedding attempt metadata and enforce lifecycle invariants."""
    op.add_column(
        "document_chunk_sets",
        sa.Column(
            "embedding_status",
            sa.String(length=20),
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),
        schema="documents",
    )
    op.add_column(
        "document_chunk_sets",
        sa.Column("embedding_started_at", sa.DateTime(timezone=True), nullable=True),
        schema="documents",
    )
    op.add_column(
        "document_chunk_sets",
        sa.Column("embedding_completed_at", sa.DateTime(timezone=True), nullable=True),
        schema="documents",
    )
    op.add_column(
        "document_chunk_sets",
        sa.Column("embedding_error_code", sa.String(length=100), nullable=True),
        schema="documents",
    )
    op.add_column(
        "document_chunk_sets",
        sa.Column("embedding_error_message", sa.Text(), nullable=True),
        schema="documents",
    )
    op.add_column(
        "document_chunk_sets",
        sa.Column(
            "embedding_attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        schema="documents",
    )
    op.add_column(
        "document_chunk_sets",
        sa.Column("embedding_claim_token", sa.Uuid(), nullable=True),
        schema="documents",
    )
    op.add_column(
        "document_chunk_sets",
        sa.Column(
            "embedding_lease_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        schema="documents",
    )

    op.create_check_constraint(
        op.f("ck_document_chunk_sets_embedding_status_valid"),
        "document_chunk_sets",
        "embedding_status IN ('PENDING', 'PROCESSING', 'EMBEDDED', 'FAILED')",
        schema="documents",
    )
    op.create_check_constraint(
        op.f("ck_document_chunk_sets_embedding_attempt_count_nonnegative"),
        "document_chunk_sets",
        "embedding_attempt_count >= 0",
        schema="documents",
    )
    op.create_check_constraint(
        op.f("ck_document_chunk_sets_embedding_claim_consistent"),
        "document_chunk_sets",
        "(embedding_status = 'PROCESSING' "
        "AND embedding_claim_token IS NOT NULL "
        "AND embedding_lease_expires_at IS NOT NULL "
        "AND embedding_started_at IS NOT NULL) "
        "OR "
        "(embedding_status != 'PROCESSING' "
        "AND embedding_claim_token IS NULL "
        "AND embedding_lease_expires_at IS NULL)",
        schema="documents",
    )
    op.create_check_constraint(
        op.f("ck_document_chunk_sets_embedding_completed_consistent"),
        "document_chunk_sets",
        "(embedding_status != 'EMBEDDED') OR "
        "(embedding_completed_at IS NOT NULL "
        "AND embedding_provider IS NOT NULL "
        "AND embedding_model IS NOT NULL "
        "AND embedding_dimensions = 768 "
        "AND embedding_task_type = 'RETRIEVAL_DOCUMENT')",
        schema="documents",
    )
    op.create_check_constraint(
        op.f("ck_document_chunk_sets_embedding_failed_consistent"),
        "document_chunk_sets",
        "(embedding_status != 'FAILED') OR "
        "(embedding_completed_at IS NOT NULL "
        "AND embedding_error_code IS NOT NULL)",
        schema="documents",
    )


def downgrade() -> None:
    """Remove embedding lifecycle constraints and metadata."""
    op.drop_constraint(
        op.f("ck_document_chunk_sets_embedding_failed_consistent"),
        "document_chunk_sets",
        schema="documents",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_document_chunk_sets_embedding_completed_consistent"),
        "document_chunk_sets",
        schema="documents",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_document_chunk_sets_embedding_claim_consistent"),
        "document_chunk_sets",
        schema="documents",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_document_chunk_sets_embedding_attempt_count_nonnegative"),
        "document_chunk_sets",
        schema="documents",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_document_chunk_sets_embedding_status_valid"),
        "document_chunk_sets",
        schema="documents",
        type_="check",
    )

    op.drop_column("document_chunk_sets", "embedding_lease_expires_at", schema="documents")
    op.drop_column("document_chunk_sets", "embedding_claim_token", schema="documents")
    op.drop_column("document_chunk_sets", "embedding_attempt_count", schema="documents")
    op.drop_column("document_chunk_sets", "embedding_error_message", schema="documents")
    op.drop_column("document_chunk_sets", "embedding_error_code", schema="documents")
    op.drop_column("document_chunk_sets", "embedding_completed_at", schema="documents")
    op.drop_column("document_chunk_sets", "embedding_started_at", schema="documents")
    op.drop_column("document_chunk_sets", "embedding_status", schema="documents")
