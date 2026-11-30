"""Shipment-to-sales-order-line allocation ORM model."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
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


class ShipmentOrderLineAllocation(Base):
    """Tenant-scoped allocation of shipment quantity to a sales-order line."""

    __tablename__ = "shipment_order_line_allocations"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "shipment_reference_id"],
            [
                "o2c.shipment_references.organization_id",
                "o2c.shipment_references.id",
            ],
            name="fk_shipment_order_line_allocations_shipment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "sales_order_line_reference_id"],
            [
                "o2c.sales_order_line_references.organization_id",
                "o2c.sales_order_line_references.id",
            ],
            name="fk_shipment_order_line_allocations_order_line",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "shipment_reference_id",
            "sales_order_line_reference_id",
        ),
        CheckConstraint(
            "allocated_quantity > 0",
            name="allocated_quantity_positive",
        ),
        Index(
            "ix_shipment_order_line_allocations_org_shipment",
            "organization_id",
            "shipment_reference_id",
        ),
        Index(
            "ix_shipment_order_line_allocations_org_order_line",
            "organization_id",
            "sales_order_line_reference_id",
        ),
        {"schema": "o2c"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    shipment_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    sales_order_line_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    allocated_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 6),
        nullable=False,
    )

    unit_of_measure_code: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    source_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
