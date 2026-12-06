"""Associate governed quality documents and COAs with production batches.

Revision ID: 9d2a6f4c8b10
Revises: 4c7d2e9a1b60
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9d2a6f4c8b10"
down_revision: str | Sequence[str] | None = "4c7d2e9a1b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_production_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=True),
        sa.Column("purpose", sa.String(length=100), nullable=False),
        sa.Column("added_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("archive_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("production_batch_reference_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'ARCHIVED')", name="ck_document_production_batches_status"),
        sa.CheckConstraint(
            "(status = 'ACTIVE' AND archived_at IS NULL AND archived_by_user_id IS NULL AND archive_reason IS NULL) "
            "OR (status = 'ARCHIVED' AND archived_at IS NOT NULL)",
            name="ck_document_production_batches_archive_state_consistent",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["platform.organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id"],
            ["documents.documents.organization_id", "documents.documents.id"],
            ondelete="RESTRICT",
            name="fk_document_production_batches_org_document",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id", "document_version_id"],
            ["documents.document_versions.organization_id", "documents.document_versions.document_id", "documents.document_versions.id"],
            ondelete="RESTRICT",
            name="fk_document_production_batches_org_document_version",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "production_batch_reference_id"],
            ["mqt.production_batch_references.organization_id", "mqt.production_batch_references.id"],
            ondelete="RESTRICT",
            name="fk_document_production_batches_org_target",
        ),
        sa.ForeignKeyConstraint(["added_by_user_id"], ["identity.users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["archived_by_user_id"], ["identity.users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id", "id"),
        schema="documents",
    )
    op.create_index(
        "ix_document_production_batches_org_document",
        "document_production_batches",
        ["organization_id", "document_id"],
        schema="documents",
    )
    op.create_index(
        "ix_document_production_batches_org_target",
        "document_production_batches",
        ["organization_id", "production_batch_reference_id"],
        schema="documents",
    )
    op.create_index(
        "uq_document_production_batches_active_link",
        "document_production_batches",
        ["organization_id", "document_id", "production_batch_reference_id", "purpose", "document_version_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
        postgresql_nulls_not_distinct=True,
        schema="documents",
    )


def downgrade() -> None:
    op.drop_index("uq_document_production_batches_active_link", table_name="document_production_batches", schema="documents")
    op.drop_index("ix_document_production_batches_org_target", table_name="document_production_batches", schema="documents")
    op.drop_index("ix_document_production_batches_org_document", table_name="document_production_batches", schema="documents")
    op.drop_table("document_production_batches", schema="documents")
