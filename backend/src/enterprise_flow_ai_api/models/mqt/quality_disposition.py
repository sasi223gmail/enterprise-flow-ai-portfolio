"""Quality disposition model for the MQT domain."""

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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class QualityDisposition(Base):
    """Approved formal outcome for a nonconformance."""

    __tablename__ = "quality_dispositions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_quality_dispositions_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "nonconformance_id"],
            [
                "mqt.nonconformances.organization_id",
                "mqt.nonconformances.id",
            ],
            name="fk_quality_dispositions_nonconformance",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "approval_request_id"],
            [
                "workflow.approval_requests.organization_id",
                "workflow.approval_requests.id",
            ],
            name="fk_quality_dispositions_approval_request",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "proposed_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_quality_dispositions_proposer_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "business_object_reference_id"),
        UniqueConstraint("organization_id", "approval_request_id"),
        UniqueConstraint(
            "organization_id",
            "nonconformance_id",
            "id",
            name="uq_quality_dispositions_org_nonconformance_id",
        ),
        CheckConstraint(
            "disposition_code IN ('RELEASE', 'REWORK', 'SCRAP', "
            "'RETURN_TO_SUPPLIER', 'HOLD')",
            name="disposition_code_valid",
        ),
        CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED')",
            name="status_valid",
        ),
        CheckConstraint(
            "(status = 'PENDING_APPROVAL' AND decided_at IS NULL) OR "
            "(status IN ('APPROVED', 'REJECTED') AND decided_at IS NOT NULL)",
            name="decision_state_consistent",
        ),
        Index(
            "ix_quality_dispositions_org_status",
            "organization_id",
            "status",
        ),
        Index(
            "ix_quality_dispositions_org_code",
            "organization_id",
            "disposition_code",
        ),
        Index(
            "uq_quality_dispositions_one_pending_per_nonconformance",
            "organization_id",
            "nonconformance_id",
            unique=True,
            postgresql_where=text("status = 'PENDING_APPROVAL'"),
            sqlite_where=text("status = 'PENDING_APPROVAL'"),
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
    approval_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    disposition_code: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING_APPROVAL"
    )
    rationale: Mapped[str] = mapped_column(String(2000), nullable=False)
    evidence_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    proposed_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    proposed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
