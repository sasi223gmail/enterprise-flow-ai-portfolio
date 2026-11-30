"""Workflow task model."""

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


class WorkflowTask(Base):
    """A human, system, or AI task within a workflow instance."""

    __tablename__ = "workflow_tasks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workflow_instance_id"],
            [
                "workflow.workflow_instances.organization_id",
                "workflow.workflow_instances.id",
            ],
            name="fk_workflow_tasks_org_instance",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "assigned_to_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_workflow_tasks_assigned_membership",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "assigned_role_id"],
            [
                "identity.roles.organization_id",
                "identity.roles.id",
            ],
            name="fk_workflow_tasks_assigned_role",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "task_type IN ('HUMAN', 'SYSTEM', 'AI')",
            name="task_type",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'READY', 'IN_PROGRESS', "
            "'COMPLETED', 'FAILED', 'CANCELLED', 'ON_HOLD')",
            name="status",
        ),
        CheckConstraint(
            "NOT (assigned_to_membership_id IS NOT NULL "
            "AND assigned_role_id IS NOT NULL)",
            name="assignment_exclusive",
        ),
        UniqueConstraint("organization_id", "id"),
        Index(
            "ix_workflow_tasks_org_instance_status",
            "organization_id",
            "workflow_instance_id",
            "status",
        ),
        Index(
            "ix_workflow_tasks_org_assigned_membership_status",
            "organization_id",
            "assigned_to_membership_id",
            "status",
        ),
        Index(
            "ix_workflow_tasks_org_assigned_role_status",
            "organization_id",
            "assigned_role_id",
            "status",
        ),
        Index(
            "ix_workflow_tasks_org_due_status",
            "organization_id",
            "due_at",
            "status",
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

    workflow_instance_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    stage_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    task_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    task_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    assigned_to_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    assigned_role_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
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
