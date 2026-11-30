"""Corrective action model for the MQT domain."""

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


class CorrectiveAction(Base):
    """Corrective or preventive action associated with a nonconformance."""

    __tablename__ = "corrective_actions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_corrective_actions_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "nonconformance_id"],
            [
                "mqt.nonconformances.organization_id",
                "mqt.nonconformances.id",
            ],
            name="fk_corrective_actions_nonconformance",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "assigned_to_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_corrective_actions_assignee_membership",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "effectiveness_checked_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_corrective_actions_effectiveness_checker_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint("organization_id", "action_number"),
        CheckConstraint(
            "action_type_code IN ('CORRECTIVE', 'PREVENTIVE')",
            name="action_type_code_valid",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name="status_valid",
        ),
        CheckConstraint(
            "effectiveness_status_code IN ('PENDING', 'EFFECTIVE', 'INEFFECTIVE')",
            name="effectiveness_status_code_valid",
        ),
        CheckConstraint(
            "(status = 'COMPLETED' AND completed_at IS NOT NULL) OR "
            "(status <> 'COMPLETED' AND completed_at IS NULL)",
            name="completion_state_consistent",
        ),
        CheckConstraint(
            "(effectiveness_status_code = 'PENDING' "
            "AND effectiveness_checked_at IS NULL "
            "AND effectiveness_checked_by_membership_id IS NULL "
            "AND effectiveness_evidence_snapshot IS NULL) OR "
            "(effectiveness_status_code IN ('EFFECTIVE', 'INEFFECTIVE') "
            "AND status = 'COMPLETED' "
            "AND effectiveness_checked_at IS NOT NULL "
            "AND effectiveness_checked_by_membership_id IS NOT NULL "
            "AND effectiveness_evidence_snapshot IS NOT NULL)",
            name="effectiveness_state_consistent",
        ),
        Index(
            "ix_corrective_actions_org_nonconformance_status",
            "organization_id",
            "nonconformance_id",
            "status",
        ),
        Index(
            "ix_corrective_actions_org_assignee_status",
            "organization_id",
            "assigned_to_membership_id",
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
    nonconformance_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    action_number: Mapped[str] = mapped_column(String(100), nullable=False)
    action_type_code: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")
    description: Mapped[str] = mapped_column(String(2000), nullable=False)
    assigned_to_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completion_evidence_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    effectiveness_status_code: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING"
    )
    effectiveness_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    effectiveness_checked_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    effectiveness_evidence_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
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
