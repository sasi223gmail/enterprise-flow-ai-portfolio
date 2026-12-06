"""Governed customer quality specification master and versioned requirements."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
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


class Customer(Base):
    """Synthetic or governed customer master record scoped to an organization."""

    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "customer_code"),
        ForeignKeyConstraint(["organization_id"], ["platform.organizations.id"], name="fk_customers_organization", ondelete="RESTRICT"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="status_valid"),
        Index("ix_customers_org_status", "organization_id", "status"),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    customer_code: Mapped[str] = mapped_column(String(20), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False, default=True, server_default=text("true"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default=text("'ACTIVE'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class CustomerQualitySpecification(Base):
    """One immutable revision of a customer or Northstar default specification."""

    __tablename__ = "customer_quality_specifications"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["platform.organizations.id"], name="fk_customer_quality_specs_organization", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "customer_id"], ["mqt.customers.organization_id", "mqt.customers.id"], name="fk_customer_quality_specs_customer", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "product_reference_id"], ["mqt.product_references.organization_id", "mqt.product_references.id"], name="fk_customer_quality_specs_product", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "source_document_id"], ["documents.documents.organization_id", "documents.documents.id"], name="fk_customer_quality_specs_document", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "source_chunk_set_id"], ["documents.document_chunk_sets.organization_id", "documents.document_chunk_sets.id"], name="fk_customer_quality_specs_chunk_set", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "specification_number", "revision"),
        UniqueConstraint("organization_id", "source_chunk_set_id"),
        CheckConstraint("scope_code IN ('GLOBAL', 'PRODUCT')", name="scope_valid"),
        CheckConstraint("status IN ('DRAFT', 'APPROVED', 'REVOKED', 'EXPIRED')", name="status_valid"),
        CheckConstraint("(scope_code = 'GLOBAL' AND product_reference_id IS NULL) OR (scope_code = 'PRODUCT' AND product_reference_id IS NOT NULL)", name="scope_product_consistent"),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="effective_dates_valid"),
        CheckConstraint("(customer_id IS NULL AND is_northstar_default = true) OR (customer_id IS NOT NULL AND is_northstar_default = false)", name="default_customer_consistent"),
        Index("ix_customer_quality_specs_lookup", "organization_id", "customer_id", "scope_code", "status", "effective_from", "effective_to"),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    is_northstar_default: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=text("false"))
    product_reference_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    scope_code: Mapped[str] = mapped_column(String(20), nullable=False)
    specification_number: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    revision: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", server_default=text("'DRAFT'"))
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_chunk_set_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_document_version: Mapped[int] = mapped_column(nullable=False)
    source_page_start: Mapped[int | None] = mapped_column(nullable=True)
    source_page_end: Mapped[int | None] = mapped_column(nullable=True)
    source_section_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    synthetic_disclaimer: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class CustomerQualitySpecificationRequirement(Base):
    """A normalized measurable requirement belonging to one specification revision."""

    __tablename__ = "customer_quality_specification_requirements"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["platform.organizations.id"], name="fk_customer_quality_spec_requirements_organization", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "specification_id"], ["mqt.customer_quality_specifications.organization_id", "mqt.customer_quality_specifications.id"], name="fk_customer_quality_spec_requirements_spec", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "specification_id", "requirement_code"),
        CheckConstraint("minimum_value IS NULL OR maximum_value IS NULL OR minimum_value <= maximum_value", name="range_valid"),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    specification_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    requirement_code: Mapped[str] = mapped_column(String(100), nullable=False)
    requirement_name: Mapped[str] = mapped_column(String(200), nullable=False)
    minimum_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    maximum_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    unit_of_measure_code: Mapped[str] = mapped_column(String(30), nullable=False)
    test_method_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_section: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
