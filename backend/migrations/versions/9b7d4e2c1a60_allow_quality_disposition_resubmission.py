"""Allow multiple historical quality disposition proposals."""

import sqlalchemy as sa
from alembic import op

revision = "9b7d4e2c1a60"
down_revision = "77ef1cab775e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_quality_dispositions_organization_id_nonconformance_id",
        "quality_dispositions",
        schema="mqt",
        type_="unique",
    )

    op.create_index(
        "uq_quality_dispositions_one_pending_per_nonconformance",
        "quality_dispositions",
        ["organization_id", "nonconformance_id"],
        unique=True,
        schema="mqt",
        postgresql_where=sa.text("status = 'PENDING_APPROVAL'"),
    )


def downgrade() -> None:
    bind = op.get_bind()

    duplicate = bind.execute(
        sa.text(
            """
            SELECT 1
            FROM mqt.quality_dispositions
            GROUP BY organization_id, nonconformance_id
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()

    if duplicate is not None:
        raise RuntimeError(
            "Cannot downgrade: multiple disposition records exist for "
            "a nonconformance. Resolve historical duplicates before "
            "restoring the original unique constraint."
        )

    op.drop_index(
        "uq_quality_dispositions_one_pending_per_nonconformance",
        table_name="quality_dispositions",
        schema="mqt",
    )

    op.create_unique_constraint(
        "uq_quality_dispositions_organization_id_nonconformance_id",
        "quality_dispositions",
        ["organization_id", "nonconformance_id"],
        schema="mqt",
    )
