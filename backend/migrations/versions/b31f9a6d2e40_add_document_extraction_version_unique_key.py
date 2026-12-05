
"""add document extraction version unique key

Revision ID: b31f9a6d2e40
Revises: 8a1ebe2f3624
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "b31f9a6d2e40"
down_revision: str | Sequence[str] | None = "8a1ebe2f3624"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the composite unique key required by the RAG extraction FK."""
    op.create_unique_constraint(
        "uq_document_extractions_org_version_id",
        "document_extractions",
        [
            "organization_id",
            "document_version_id",
            "id",
        ],
        schema="documents",
    )


def downgrade() -> None:
    """Remove the composite unique key."""
    op.drop_constraint(
        "uq_document_extractions_org_version_id",
        "document_extractions",
        schema="documents",
        type_="unique",
    )

