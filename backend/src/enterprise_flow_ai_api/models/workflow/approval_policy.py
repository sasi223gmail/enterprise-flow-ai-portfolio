"""Approval policy model for the workflow schema."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from enterprise_flow_ai_api.db.session import Base

if TYPE_CHECKING:
    from enterprise_flow_ai_api.models.workflow.approval_policy_version import (
        ApprovalPolicyVersion,
    )


class ApprovalPolicy(Base):
    """Tenant-owned logical approval policy."""

    __tablename__ = "approval_policies"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE')",
            name="status",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "code"),
        Index(
            "ix_approval_policies_org_status",
            "organization_id",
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
        ForeignKey(
            "platform.organizations.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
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

    versions: Mapped[list[ApprovalPolicyVersion]] = relationship(
        back_populates="approval_policy",
        order_by="ApprovalPolicyVersion.version_number",
    )
