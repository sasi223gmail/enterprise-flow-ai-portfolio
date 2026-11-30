"""Approval request model for the workflow schema."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class ApprovalRequest(Base):
    """A tenant-owned request for a formal business approval."""

    __tablename__ = "approval_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workflow_task_id"],
            [
                "workflow.workflow_tasks.organization_id",
                "workflow.workflow_tasks.id",
            ],
            name="fk_approval_requests_org_workflow_task",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "approval_policy_version_id"],
            [
                "workflow.approval_policy_versions.organization_id",
                "workflow.approval_policy_versions.id",
            ],
            name="fk_approval_requests_org_policy_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_approval_requests_org_business_object",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "requested_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_approval_requests_requester_membership",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'EXPIRED')",
            name="status",
        ),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > submitted_at",
            name="expiry_after_submission",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "request_code"),
        Index(
            "ix_approval_requests_org_status_submitted",
            "organization_id",
            "status",
            "submitted_at",
        ),
        Index(
            "ix_approval_requests_org_business_object",
            "organization_id",
            "business_object_reference_id",
        ),
        Index(
            "ix_approval_requests_org_policy_version",
            "organization_id",
            "approval_policy_version_id",
        ),
        {"schema": "workflow"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform.organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )

    workflow_task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    approval_policy_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    business_object_reference_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    request_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    requested_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    request_reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    request_snapshot: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
    )

    correlation_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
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
