
"""Add pgvector embedding storage to document chunks.

Revision ID: e91c4a72b603
Revises: d6a2c9f41b73
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "e91c4a72b603"
down_revision: str | Sequence[str] | None = "d6a2c9f41b73"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the nullable 768-dimensional embedding vector."""
    op.add_column(
        "document_chunks",
        sa.Column("embedding", Vector(768), nullable=True),
        schema="documents",
    )


def downgrade() -> None:
    """Remove the embedding vector column."""
    op.drop_column(
        "document_chunks",
        "embedding",
        schema="documents",
    )
