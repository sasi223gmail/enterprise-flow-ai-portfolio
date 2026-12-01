"""Align service principal membership foreign key name."""

from alembic import op

revision = "77ef1cab775e"
down_revision = "c4e8a91f2d70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "fk_organization_memberships_service_principal",
        "organization_memberships",
        schema="identity",
        type_="foreignkey",
    )

    op.create_foreign_key(
        "fk_organization_memberships_service_principal_id_servic_9602",
        "organization_memberships",
        "service_principals",
        ["service_principal_id"],
        ["id"],
        source_schema="identity",
        referent_schema="identity",
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_organization_memberships_service_principal_id_servic_9602",
        "organization_memberships",
        schema="identity",
        type_="foreignkey",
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
