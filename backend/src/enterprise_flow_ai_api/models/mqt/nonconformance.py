"""Nonconformance model for the MQT domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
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


class Nonconformance(Base):
    """Formal quality issue raised from a failed batch inspection."""

    __tablename__ = "nonconformances"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_nonconformances_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "production_batch_reference_id"],
            [
                "mqt.production_batch_references.organization_id",
                "mqt.production_batch_references.id",
            ],
            name="fk_nonconformances_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "production_batch_reference_id",
                "quality_inspection_id",
            ],
            [
                "mqt.quality_inspections.organization_id",
                "mqt.quality_inspections.production_batch_reference_id",
                "mqt.quality_inspections.id",
            ],
            name="fk_nonconformances_batch_inspection",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "detected_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_nonconformances_detector_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint("organization_id", "quality_inspection_id"),
        UniqueConstraint("organization_id", "nonconformance_number"),
        UniqueConstraint(
            "organization_id",
            "production_batch_reference_id",
            "id",
            name="uq_nonconformances_org_batch_id",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'UNDER_REVIEW', 'DISPOSITION_PENDING', "
            "'DISPOSITIONED', 'CLOSED')",
            name="status_valid",
        ),
        CheckConstraint(
            "reason_code IN ('SPECIFICATION_FAILURE', 'PROCESS_DEVIATION', "
            "'MATERIAL_DEFECT', 'PRODUCT_MISMATCH', 'CONTAMINATION', "
            "'DOCUMENTATION_ERROR', 'OTHER')",
            name="reason_code_valid",
        ),
        CheckConstraint(
            "severity_code IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="severity_code_valid",
        ),
        Index(
            "ix_nonconformances_org_batch_status",
            "organization_id",
            "production_batch_reference_id",
            "status",
        ),
        Index(
            "ix_nonconformances_org_status_severity",
            "organization_id",
            "status",
            "severity_code",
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
    production_batch_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    quality_inspection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    nonconformance_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")
    reason_code: Mapped[str] = mapped_column(String(50), nullable=False)
    severity_code: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    detected_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    failure_evidence_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False
    )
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
