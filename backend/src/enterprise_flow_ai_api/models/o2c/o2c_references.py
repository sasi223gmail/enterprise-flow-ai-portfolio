"""Typed Order-to-Cash external business reference models."""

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


class CustomerReference(Base):
    """Tenant-scoped reference to an external customer."""

    __tablename__ = "customer_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_customer_references_object",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        CheckConstraint(
            "credit_limit IS NULL OR credit_limit >= 0",
            name="credit_limit_nonnegative",
        ),
        Index(
            "ix_customer_references_org_code",
            "organization_id",
            "customer_code",
        ),
        {"schema": "o2c"},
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
    customer_code: Mapped[str] = mapped_column(String(100), nullable=False)
    customer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ACTIVE")
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    credit_currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    payment_terms_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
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


class SalesOrderReference(Base):
    """Tenant-scoped reference to an external sales order."""

    __tablename__ = "sales_order_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_sales_order_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "customer_reference_id"],
            [
                "o2c.customer_references.organization_id",
                "o2c.customer_references.id",
            ],
            name="fk_sales_order_references_customer",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        CheckConstraint(
            "total_amount IS NULL OR total_amount >= 0",
            name="total_amount_nonnegative",
        ),
        Index(
            "ix_sales_order_references_org_customer",
            "organization_id",
            "customer_reference_id",
        ),
        Index(
            "ix_sales_order_references_org_status",
            "organization_id",
            "status",
        ),
        {"schema": "o2c"},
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
    customer_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    order_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    order_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    requested_ship_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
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


class SalesOrderLineReference(Base):
    """Tenant-scoped reference to an individual external sales-order line."""

    __tablename__ = "sales_order_line_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_sales_order_line_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "sales_order_reference_id"],
            [
                "o2c.sales_order_references.organization_id",
                "o2c.sales_order_references.id",
            ],
            name="fk_sales_order_line_references_order",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint("organization_id", "sales_order_reference_id", "line_number"),
        CheckConstraint("line_number > 0", name="line_number_positive"),
        CheckConstraint("ordered_quantity > 0", name="ordered_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_nonnegative"),
        CheckConstraint("line_amount >= 0", name="line_amount_nonnegative"),
        Index(
            "ix_sales_order_line_references_org_order",
            "organization_id",
            "sales_order_reference_id",
        ),
        {"schema": "o2c"},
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
    sales_order_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    line_number: Mapped[int] = mapped_column(nullable=False)
    item_code: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_of_measure_code: Mapped[str] = mapped_column(String(20), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    line_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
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


class ShipmentReference(Base):
    """Tenant-scoped reference to an external shipment."""

    __tablename__ = "shipment_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_shipment_references_object",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        CheckConstraint(
            "delivered_at IS NULL OR shipped_at IS NULL OR delivered_at >= shipped_at",
            name="delivery_after_shipment",
        ),
        Index(
            "ix_shipment_references_org_status",
            "organization_id",
            "status",
        ),
        {"schema": "o2c"},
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
    shipment_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    shipped_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    carrier_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    tracking_number: Mapped[str | None] = mapped_column(String(150), nullable=True)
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


class InvoiceReference(Base):
    """Tenant-scoped reference to an external customer invoice."""

    __tablename__ = "invoice_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_invoice_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "customer_reference_id"],
            [
                "o2c.customer_references.organization_id",
                "o2c.customer_references.id",
            ],
            name="fk_invoice_references_customer",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "sales_order_reference_id"],
            [
                "o2c.sales_order_references.organization_id",
                "o2c.sales_order_references.id",
            ],
            name="fk_invoice_references_order",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        CheckConstraint("invoice_amount >= 0", name="invoice_amount_nonnegative"),
        CheckConstraint("balance_due >= 0", name="balance_due_nonnegative"),
        CheckConstraint(
            "balance_due <= invoice_amount",
            name="balance_not_above_invoice",
        ),
        CheckConstraint(
            "due_date IS NULL OR invoice_date IS NULL OR due_date >= invoice_date",
            name="due_date_after_invoice_date",
        ),
        Index(
            "ix_invoice_references_org_customer",
            "organization_id",
            "customer_reference_id",
        ),
        Index(
            "ix_invoice_references_org_order",
            "organization_id",
            "sales_order_reference_id",
        ),
        Index(
            "ix_invoice_references_org_status",
            "organization_id",
            "status",
        ),
        {"schema": "o2c"},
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
    customer_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    sales_order_reference_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    invoice_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    invoice_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    balance_due: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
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
