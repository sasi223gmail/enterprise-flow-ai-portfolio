"""Typed Manufacturing Quality and Traceability reference models."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class ProductReference(Base):
    """Tenant-scoped reference to an external product."""

    __tablename__ = "product_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_product_references_object",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint("organization_id", "product_code"),
        CheckConstraint(
            "product_type_code IN ('FINISHED_GOOD', 'RAW_MATERIAL', 'PACKAGING')",
            name="product_type_code_valid",
        ),
        Index(
            "ix_product_references_org_type_status",
            "organization_id",
            "product_type_code",
            "status",
        ),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    business_object_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    product_code: Mapped[str] = mapped_column(String(100), nullable=False)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    product_type_code: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    base_unit_of_measure_code: Mapped[str] = mapped_column(String(20), nullable=False)
    source_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class MaterialLotReference(Base):
    """Tenant-scoped reference to an external material or packaging lot."""

    __tablename__ = "material_lot_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_material_lot_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_reference_id"],
            [
                "mqt.product_references.organization_id",
                "mqt.product_references.id",
            ],
            name="fk_material_lot_references_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "facility_id"],
            [
                "platform.facilities.organization_id",
                "platform.facilities.id",
            ],
            name="fk_material_lot_references_facility",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint("organization_id", "product_reference_id", "lot_number"),
        CheckConstraint(
            "expiry_date IS NULL OR manufactured_date IS NULL "
            "OR expiry_date >= manufactured_date",
            name="expiry_after_manufacture",
        ),
        Index(
            "ix_material_lot_references_org_status",
            "organization_id",
            "status",
        ),
        Index(
            "ix_material_lot_references_org_facility_status",
            "organization_id",
            "facility_id",
            "status",
        ),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    business_object_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    product_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    lot_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    manufactured_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ProductionBatchReference(Base):
    """Tenant-scoped reference to an external finished-product batch."""

    __tablename__ = "production_batch_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_production_batch_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "production_order_business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_production_batch_references_production_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_reference_id"],
            [
                "mqt.product_references.organization_id",
                "mqt.product_references.id",
            ],
            name="fk_production_batch_references_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "facility_id"],
            [
                "platform.facilities.organization_id",
                "platform.facilities.id",
            ],
            name="fk_production_batch_references_facility",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint(
            "organization_id", "production_order_business_object_reference_id"
        ),
        UniqueConstraint("organization_id", "batch_number"),
        CheckConstraint(
            "produced_quantity IS NULL OR produced_quantity > 0",
            name="produced_quantity_positive",
        ),
        CheckConstraint(
            "produced_quantity IS NULL OR unit_of_measure_code IS NOT NULL",
            name="produced_quantity_requires_uom",
        ),
        CheckConstraint(
            "production_completed_at IS NULL "
            "OR production_started_at IS NULL "
            "OR production_completed_at >= production_started_at",
            name="completion_after_start",
        ),
        Index(
            "ix_production_batch_references_org_product_status",
            "organization_id",
            "product_reference_id",
            "status",
        ),
        Index(
            "ix_production_batch_references_org_facility_status",
            "organization_id",
            "facility_id",
            "status",
        ),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    business_object_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    product_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    production_order_business_object_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    batch_number: Mapped[str] = mapped_column(String(100), nullable=False)
    facility_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    production_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    production_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    formula_version_code: Mapped[str] = mapped_column(String(100), nullable=False)
    formula_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    packaging_configuration_code: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    packaging_configuration_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False
    )
    produced_quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    unit_of_measure_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    source_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
