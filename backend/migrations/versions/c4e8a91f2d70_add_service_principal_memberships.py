"""Add service principals and support non-human memberships."""

import sqlalchemy as sa
from alembic import op

revision = "c4e8a91f2d70"
down_revision = "71c6c122b6fc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_principals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE')",
            name="status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        schema="identity",
    )

    op.alter_column(
        "organization_memberships",
        "user_id",
        schema="identity",
        existing_type=sa.Uuid(),
        nullable=True,
    )

    op.add_column(
        "organization_memberships",
        sa.Column("service_principal_id", sa.Uuid(), nullable=True),
        schema="identity",
    )

    op.create_foreign_key(
        "fk_organization_memberships_service_principal",
        "organization_memberships",
        "service_principals",
        ["service_principal_id"],
        ["id"],
        source_schema="identity",
        referent_schema="identity",
        ondelete="RESTRICT",
    )

    op.create_check_constraint(
        "membership_identity_exactly_one",
        "organization_memberships",
        "(user_id IS NOT NULL AND service_principal_id IS NULL) OR "
        "(user_id IS NULL AND service_principal_id IS NOT NULL)",
        schema="identity",
    )

    op.drop_index(
        "uq_organization_memberships_active_user_org",
        table_name="organization_memberships",
        schema="identity",
    )

    op.create_index(
        "uq_organization_memberships_active_user_org",
        "organization_memberships",
        ["user_id", "organization_id"],
        unique=True,
        schema="identity",
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_index(
        "uq_organization_memberships_active_service_principal_org",
        "organization_memberships",
        ["service_principal_id", "organization_id"],
        unique=True,
        schema="identity",
        postgresql_where=sa.text(
            "status = 'ACTIVE' AND service_principal_id IS NOT NULL"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_organization_memberships_active_service_principal_org",
        table_name="organization_memberships",
        schema="identity",
    )

    op.drop_index(
        "uq_organization_memberships_active_user_org",
        table_name="organization_memberships",
        schema="identity",
    )

    op.drop_constraint(
        "membership_identity_exactly_one",
        "organization_memberships",
        schema="identity",
        type_="check",
    )

    op.drop_constraint(
        "fk_organization_memberships_service_principal_id_service_principals",
        "organization_memberships",
        schema="identity",
        type_="foreignkey",
    )

    op.drop_column(
        "organization_memberships",
        "service_principal_id",
        schema="identity",
    )

    # This intentionally fails if service-principal memberships still exist.
    # Such memberships must be migrated or removed before downgrading.
    op.alter_column(
        "organization_memberships",
        "user_id",
        schema="identity",
        existing_type=sa.Uuid(),
        nullable=False,
    )

    op.create_index(
        "uq_organization_memberships_active_user_org",
        "organization_memberships",
        ["user_id", "organization_id"],
        unique=True,
        schema="identity",
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.drop_table("service_principals", schema="identity")
