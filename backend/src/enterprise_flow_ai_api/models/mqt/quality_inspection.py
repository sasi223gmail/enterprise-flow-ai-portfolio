"""Quality inspection model for the MQT domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class QualityInspection(Base):
    """One physical sample inspected against a production batch."""

    __tablename__ = "quality_inspections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_quality_inspections_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "production_batch_reference_id"],
            [
                "mqt.production_batch_references.organization_id",
                "mqt.production_batch_references.id",
            ],
            name="fk_quality_inspections_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "inspection_plan_reference_id"],
            [
                "mqt.inspection_plan_references.organization_id",
                "mqt.inspection_plan_references.id",
            ],
            name="fk_quality_inspections_plan",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "sampled_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_quality_inspections_sampler_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint(
            "organization_id",
            "production_batch_reference_id",
            "id",
            name="uq_quality_inspections_org_batch_id",
        ),
        UniqueConstraint(
            "organization_id",
            "production_batch_reference_id",
            "sample_sequence",
        ),
        CheckConstraint("sample_sequence > 0", name="sample_sequence_positive"),
        CheckConstraint(
            "status IN ('IN_PROGRESS', 'PASSED', 'FAILED', 'CANCELLED')",
            name="status_valid",
        ),
        CheckConstraint(
            "(status = 'IN_PROGRESS' AND completed_at IS NULL) OR "
            "(status IN ('PASSED', 'FAILED', 'CANCELLED') "
            "AND completed_at IS NOT NULL)",
            name="completion_state_consistent",
        ),
        Index(
            "ix_quality_inspections_org_batch_status",
            "organization_id",
            "production_batch_reference_id",
            "status",
        ),
        Index(
            "ix_quality_inspections_org_sampled_at",
            "organization_id",
            "sampled_at",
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
    inspection_plan_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    sample_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_identifier: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="IN_PROGRESS"
    )
    sampled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    sampled_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    inspection_plan_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False
    )
    customer_requirement_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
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
