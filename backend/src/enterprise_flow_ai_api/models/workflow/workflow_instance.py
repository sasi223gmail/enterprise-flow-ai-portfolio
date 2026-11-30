"""Workflow execution instance model."""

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
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class WorkflowInstance(Base):
    """A tenant-owned execution pinned to an exact workflow version."""

    __tablename__ = "workflow_instances"
    __table_args__ = (
        ForeignKeyConstraint(
            [
                "organization_id",
                "workflow_definition_id",
                "workflow_definition_version_id",
            ],
            [
                "workflow.workflow_definition_versions.organization_id",
                "workflow.workflow_definition_versions.workflow_definition_id",
                "workflow.workflow_definition_versions.id",
            ],
            name="fk_workflow_instances_org_definition_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "initiated_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_workflow_instances_initiator_membership",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'COMPLETED', "
            "'FAILED', 'CANCELLED', 'ON_HOLD')",
            name="status",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "idempotency_key"),
        Index(
            "ix_workflow_instances_org_status_created",
            "organization_id",
            "status",
            "created_at",
        ),
        Index(
            "ix_workflow_instances_org_definition",
            "organization_id",
            "workflow_definition_id",
        ),
        Index(
            "ix_workflow_instances_correlation",
            "organization_id",
            "correlation_id",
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

    workflow_definition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    workflow_definition_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    current_stage_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    correlation_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    initiated_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(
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
