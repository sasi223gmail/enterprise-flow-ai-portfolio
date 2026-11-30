"""Organization membership model."""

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
    from enterprise_flow_ai_api.models.identity.user import User
    from enterprise_flow_ai_api.models.identity.user_role_assignment import (
        UserRoleAssignment,
    )
    from enterprise_flow_ai_api.models.platform.organization import Organization


class OrganizationMembership(Base):
    """Connects a global user to a customer organization."""

    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        Index(
            "uq_organization_memberships_active_user_org",
            "user_id",
            "organization_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE')",
            name="status",
        ),
        {"schema": "identity"},
    )
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform.organizations.id", ondelete="RESTRICT"),
        nullable=False,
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

    user: Mapped[User] = relationship(back_populates="memberships")

    organization: Mapped[Organization] = relationship(
        back_populates="memberships",
    )

    role_assignments: Mapped[list[UserRoleAssignment]] = relationship(
        back_populates="membership",
        primaryjoin=(
            "and_("
            "OrganizationMembership.organization_id "
            "== UserRoleAssignment.organization_id, "
            "OrganizationMembership.id "
            "== foreign(UserRoleAssignment.membership_id)"
            ")"
        ),
        overlaps="user_assignments",
    )
