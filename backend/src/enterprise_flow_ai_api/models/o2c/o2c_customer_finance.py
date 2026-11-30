"""Typed O2C customer dispute, deduction, and cash application models."""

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


class CustomerDispute(Base):
    """Tenant-scoped customer dispute against one customer invoice."""

    __tablename__ = "customer_disputes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_customer_disputes_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "invoice_reference_id"],
            [
                "o2c.invoice_references.organization_id",
                "o2c.invoice_references.id",
            ],
            name="fk_customer_disputes_invoice",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        CheckConstraint(
            "disputed_amount > 0",
            name="disputed_amount_positive",
        ),
        CheckConstraint(
            "resolution_date IS NULL OR resolution_date >= dispute_date",
            name="resolution_date_after_dispute",
        ),
        Index(
            "ix_customer_disputes_org_invoice",
            "organization_id",
            "invoice_reference_id",
        ),
        Index(
            "ix_customer_disputes_org_status",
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
    invoice_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    dispute_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(50), nullable=False)
    disputed_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    dispute_date: Mapped[date] = mapped_column(Date, nullable=False)
    resolution_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    resolution_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)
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


class DeductionReference(Base):
    """Tenant-scoped customer deduction against one customer invoice."""

    __tablename__ = "deduction_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_deduction_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "invoice_reference_id"],
            [
                "o2c.invoice_references.organization_id",
                "o2c.invoice_references.id",
            ],
            name="fk_deduction_references_invoice",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        CheckConstraint(
            "deduction_amount > 0",
            name="deduction_amount_positive",
        ),
        Index(
            "ix_deduction_references_org_invoice",
            "organization_id",
            "invoice_reference_id",
        ),
        Index(
            "ix_deduction_references_org_status",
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
    invoice_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    deduction_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(50), nullable=False)
    deduction_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    deduction_date: Mapped[date] = mapped_column(Date, nullable=False)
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


class CashApplicationReference(Base):
    """Tenant-scoped customer cash receipt available for invoice allocation."""

    __tablename__ = "cash_application_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_cash_application_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "customer_reference_id"],
            [
                "o2c.customer_references.organization_id",
                "o2c.customer_references.id",
            ],
            name="fk_cash_application_references_customer",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        CheckConstraint(
            "unapplied_amount >= 0",
            name="unapplied_amount_nonnegative",
        ),
        CheckConstraint(
            "unapplied_amount <= received_amount",
            name="unapplied_amount_not_above_received",
        ),
        Index(
            "ix_cash_application_references_org_customer",
            "organization_id",
            "customer_reference_id",
        ),
        Index(
            "ix_cash_application_references_org_status",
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
    receipt_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    payment_method_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    remittance_reference: Mapped[str | None] = mapped_column(String(150), nullable=True)
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    received_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unapplied_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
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
