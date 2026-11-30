"""Approval decision model for the workflow schema."""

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
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class ApprovalDecision(Base):
    """The final decision recorded for an individual approval assignment."""

    __tablename__ = "approval_decisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "approval_assignment_id"],
            [
                "workflow.approval_assignments.organization_id",
                "workflow.approval_assignments.id",
            ],
            name="fk_approval_decisions_org_assignment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "decided_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_approval_decisions_decider_membership",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "decision IN ('APPROVED', 'REJECTED')",
            name="decision",
        ),
        UniqueConstraint(
            "organization_id",
            "approval_assignment_id",
        ),
        Index(
            "ix_approval_decisions_org_decider_decided_at",
            "organization_id",
            "decided_by_membership_id",
            "decided_at",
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

    approval_assignment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    decided_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    decision: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    comments: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
