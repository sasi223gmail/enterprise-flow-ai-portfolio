"""Inspection plan reference model for the MQT domain."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class InspectionPlanReference(Base):
    """Tenant-scoped reference to an externally managed inspection plan version."""

    __tablename__ = "inspection_plan_references"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_inspection_plan_references_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_reference_id"],
            [
                "mqt.product_references.organization_id",
                "mqt.product_references.id",
            ],
            name="fk_inspection_plan_references_product",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint(
            "organization_id",
            "product_reference_id",
            "plan_code",
            "plan_version_code",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL "
            "OR effective_to >= effective_from",
            name="effective_end_after_start",
        ),
        Index(
            "ix_inspection_plan_references_org_product_status",
            "organization_id",
            "product_reference_id",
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
    plan_code: Mapped[str] = mapped_column(String(100), nullable=False)
    plan_version_code: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    plan_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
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
