"""Cash application to invoice allocation ORM model."""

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


class CashApplicationInvoiceAllocation(Base):
    """Tenant-scoped allocation of a cash receipt to a customer invoice."""

    __tablename__ = "cash_application_invoice_allocations"

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "cash_application_reference_id"],
            [
                "o2c.cash_application_references.organization_id",
                "o2c.cash_application_references.id",
            ],
            name="fk_cash_application_invoice_allocations_cash_application",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "invoice_reference_id"],
            [
                "o2c.invoice_references.organization_id",
                "o2c.invoice_references.id",
            ],
            name="fk_cash_application_invoice_allocations_invoice",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "cash_application_reference_id",
            "invoice_reference_id",
        ),
        CheckConstraint(
            "allocated_amount > 0",
            name="allocated_amount_positive",
        ),
        Index(
            "ix_cash_application_invoice_allocations_org_cash_application",
            "organization_id",
            "cash_application_reference_id",
        ),
        Index(
            "ix_cash_application_invoice_allocations_org_invoice",
            "organization_id",
            "invoice_reference_id",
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

    cash_application_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    invoice_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )

    currency_code: Mapped[str] = mapped_column(
        String(3),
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
