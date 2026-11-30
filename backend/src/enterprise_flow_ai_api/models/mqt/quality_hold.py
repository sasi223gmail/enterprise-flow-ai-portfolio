"""Quality hold model for the MQT domain."""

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


class QualityHold(Base):
    """Operational restriction placed on a batch for a nonconformance."""

    __tablename__ = "quality_holds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_quality_holds_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "production_batch_reference_id"],
            [
                "mqt.production_batch_references.organization_id",
                "mqt.production_batch_references.id",
            ],
            name="fk_quality_holds_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "production_batch_reference_id",
                "nonconformance_id",
            ],
            [
                "mqt.nonconformances.organization_id",
                "mqt.nonconformances.production_batch_reference_id",
                "mqt.nonconformances.id",
            ],
            name="fk_quality_holds_batch_nonconformance",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "placed_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_quality_holds_placer_membership",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "released_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_quality_holds_releaser_membership",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "nonconformance_id",
                "release_quality_disposition_id",
            ],
            [
                "mqt.quality_dispositions.organization_id",
                "mqt.quality_dispositions.nonconformance_id",
                "mqt.quality_dispositions.id",
            ],
            name="fk_quality_holds_release_disposition",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint("organization_id", "nonconformance_id"),
        UniqueConstraint("organization_id", "hold_number"),
        CheckConstraint(
            "status IN ('ACTIVE', 'RELEASED')",
            name="status_valid",
        ),
        CheckConstraint(
            "hold_reason_code IN ('FAILED_INSPECTION', 'QUALITY_REVIEW', 'OTHER')",
            name="hold_reason_code_valid",
        ),
        CheckConstraint(
            "(status = 'ACTIVE' "
            "AND released_at IS NULL "
            "AND released_by_membership_id IS NULL "
            "AND release_reason IS NULL "
            "AND release_quality_disposition_id IS NULL) "
            "OR "
            "(status = 'RELEASED' "
            "AND released_at IS NOT NULL "
            "AND released_by_membership_id IS NOT NULL "
            "AND release_reason IS NOT NULL "
            "AND release_quality_disposition_id IS NOT NULL)",
            name="release_state_consistent",
        ),
        Index(
            "ix_quality_holds_org_batch_status",
            "organization_id",
            "production_batch_reference_id",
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
    production_batch_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    nonconformance_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    hold_number: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ACTIVE")
    hold_reason_code: Mapped[str] = mapped_column(String(50), nullable=False)
    hold_description: Mapped[str] = mapped_column(String(2000), nullable=False)
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    placed_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    released_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    release_reason: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    release_quality_disposition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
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
