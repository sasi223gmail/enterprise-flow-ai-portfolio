"""Reconciliation run model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class ReconciliationRun(Base):
    """One execution of a reconciliation workflow task."""

    __tablename__ = "reconciliation_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workflow_task_id"],
            [
                "workflow.workflow_tasks.organization_id",
                "workflow.workflow_tasks.id",
            ],
            name="fk_reconciliation_runs_org_task",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "facility_id"],
            [
                "platform.facilities.organization_id",
                "platform.facilities.id",
            ],
            name="fk_reconciliation_runs_org_facility",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "triggered_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_reconciliation_runs_triggered_by_membership",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "workflow_task_id", "rerun_of_id"],
            [
                "workflow.reconciliation_runs.organization_id",
                "workflow.reconciliation_runs.workflow_task_id",
                "workflow.reconciliation_runs.id",
            ],
            name="fk_reconciliation_runs_org_task_predecessor",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')",
            name="status",
        ),
        CheckConstraint(
            "trigger_type IN ('WORKFLOW', 'MANUAL', 'SCHEDULED', 'EVENT')",
            name="trigger_type",
        ),
        CheckConstraint(
            "rerun_of_id IS NULL OR rerun_of_id <> id",
            name="rerun_not_self",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "workflow_task_id",
            "id",
        ),
        UniqueConstraint(
            "organization_id",
            "workflow_task_id",
            "idempotency_key",
        ),
        Index(
            "uq_reconciliation_runs_one_active_per_task",
            "organization_id",
            "workflow_task_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED', 'RUNNING')"),
        ),
        Index(
            "ix_reconciliation_runs_org_task_created",
            "organization_id",
            "workflow_task_id",
            "created_at",
        ),
        Index(
            "ix_reconciliation_runs_org_status_created",
            "organization_id",
            "status",
            "created_at",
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

    workflow_task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    reconciliation_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    rule_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="QUEUED",
        server_default=text("'QUEUED'"),
    )

    trigger_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    triggered_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    rerun_of_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    source_watermarks: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    rule_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    correlation_id: Mapped[str | None] = mapped_column(
        String(255),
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
