"""Create customer specification tables.
Revision ID: 4c7d2e9a1b60
Revises: f3a91c6d8e20
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4c7d2e9a1b60"
down_revision: str | Sequence[str] | None = "f3a91c6d8e20"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("customers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("customer_code", sa.String(20), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE','INACTIVE')", name="ck_customers_status_valid"),
        sa.ForeignKeyConstraint(["organization_id"], ["platform.organizations.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id","id"), sa.UniqueConstraint("organization_id","customer_code"), schema="mqt")
    op.create_index("ix_customers_org_status","customers",["organization_id","status"],schema="mqt")
    op.create_table("customer_quality_specifications",
        sa.Column("id",sa.Uuid(),primary_key=True), sa.Column("organization_id",sa.Uuid(),nullable=False),
        sa.Column("customer_id",sa.Uuid(),nullable=True), sa.Column("is_northstar_default",sa.Boolean(),server_default=sa.text("false"),nullable=False),
        sa.Column("product_reference_id",sa.Uuid(),nullable=True), sa.Column("scope_code",sa.String(20),nullable=False),
        sa.Column("specification_number",sa.String(100),nullable=False), sa.Column("title",sa.String(250),nullable=False),
        sa.Column("revision",sa.String(50),nullable=False), sa.Column("status",sa.String(20),server_default=sa.text("'DRAFT'"),nullable=False),
        sa.Column("effective_from",sa.Date(),nullable=False), sa.Column("effective_to",sa.Date(),nullable=True),
        sa.Column("source_document_id",sa.Uuid(),nullable=False), sa.Column("source_chunk_set_id",sa.Uuid(),nullable=False),
        sa.Column("source_document_version",sa.Integer(),nullable=False), sa.Column("source_page_start",sa.Integer(),nullable=True),
        sa.Column("source_page_end",sa.Integer(),nullable=True), sa.Column("source_section_path",sa.String(500),nullable=True),
        sa.Column("synthetic_disclaimer",sa.Text(),nullable=True),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("scope_code IN ('GLOBAL','PRODUCT')",name="ck_customer_quality_specifications_scope_valid"),
        sa.CheckConstraint("status IN ('DRAFT','APPROVED','REVOKED','EXPIRED')",name="ck_customer_quality_specifications_status_valid"),
        sa.CheckConstraint("(scope_code='GLOBAL' AND product_reference_id IS NULL) OR (scope_code='PRODUCT' AND product_reference_id IS NOT NULL)",name="ck_customer_quality_specifications_scope_product_consistent"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to >= effective_from",name="ck_customer_quality_specifications_effective_dates_valid"),
        sa.CheckConstraint("(customer_id IS NULL AND is_northstar_default=true) OR (customer_id IS NOT NULL AND is_northstar_default=false)",name="ck_customer_quality_specifications_default_customer_consistent"),
        sa.ForeignKeyConstraint(["organization_id"],["platform.organizations.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id","customer_id"],["mqt.customers.organization_id","mqt.customers.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id","product_reference_id"],["mqt.product_references.organization_id","mqt.product_references.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id","source_document_id"],["documents.documents.organization_id","documents.documents.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id","source_chunk_set_id"],["documents.document_chunk_sets.organization_id","documents.document_chunk_sets.id"],ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id","id"),sa.UniqueConstraint("organization_id","specification_number","revision"),sa.UniqueConstraint("organization_id","source_chunk_set_id"),schema="mqt")
    op.create_index("ix_customer_quality_specs_lookup","customer_quality_specifications",["organization_id","customer_id","scope_code","status","effective_from","effective_to"],schema="mqt")
    op.create_table("customer_quality_specification_requirements",
        sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("organization_id",sa.Uuid(),nullable=False),
        sa.Column("specification_id",sa.Uuid(),nullable=False),sa.Column("requirement_code",sa.String(100),nullable=False),
        sa.Column("requirement_name",sa.String(200),nullable=False),sa.Column("minimum_value",sa.Numeric(18,6),nullable=True),
        sa.Column("maximum_value",sa.Numeric(18,6),nullable=True),sa.Column("unit_of_measure_code",sa.String(30),nullable=False),
        sa.Column("test_method_code",sa.String(100),nullable=True),sa.Column("source_page",sa.Integer(),nullable=True),
        sa.Column("source_section",sa.String(500),nullable=True),sa.Column("source_snapshot",postgresql.JSONB(),nullable=True),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("minimum_value IS NULL OR maximum_value IS NULL OR minimum_value <= maximum_value",name="ck_customer_quality_specification_requirements_range_valid"),
        sa.ForeignKeyConstraint(["organization_id"],["platform.organizations.id"],ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id","specification_id"],["mqt.customer_quality_specifications.organization_id","mqt.customer_quality_specifications.id"],ondelete="RESTRICT"),
        sa.UniqueConstraint("organization_id","specification_id","requirement_code"),schema="mqt")

def downgrade() -> None:
    op.drop_table("customer_quality_specification_requirements",schema="mqt")
    op.drop_index("ix_customer_quality_specs_lookup",table_name="customer_quality_specifications",schema="mqt")
    op.drop_table("customer_quality_specifications",schema="mqt")
    op.drop_index("ix_customers_org_status",table_name="customers",schema="mqt")
    op.drop_table("customers",schema="mqt")
