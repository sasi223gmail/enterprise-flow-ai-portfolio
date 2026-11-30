"""Organization- and facility-scoped user role assignment model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from enterprise_flow_ai_api.db.session import Base

if TYPE_CHECKING:
    from enterprise_flow_ai_api.models.identity.organization_membership import (
        OrganizationMembership,
    )
    from enterprise_flow_ai_api.models.identity.role import Role


class UserRoleAssignment(Base):
    """Assigns a role to a membership at organization or facility scope."""

    __tablename__ = "user_role_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "facility_id"],
            [
                "platform.facilities.organization_id",
                "platform.facilities.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "role_id"],
            ["identity.roles.organization_id", "identity.roles.id"],
            name="fk_user_role_assignments_org_role",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'REVOKED')",
            name="status",
        ),
        Index(
            "uq_user_role_assignments_active_org_scope",
            "membership_id",
            "role_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE' AND facility_id IS NULL"),
        ),
        Index(
            "uq_user_role_assignments_active_facility_scope",
            "membership_id",
            "role_id",
            "facility_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE' AND facility_id IS NOT NULL"),
        ),
        Index(
            "ix_user_role_assignments_org_facility",
            "organization_id",
            "facility_id",
            postgresql_where=text("facility_id IS NOT NULL"),
        ),
        Index(
            "ix_user_role_assignments_org_membership",
            "organization_id",
            "membership_id",
        ),
        Index(
            "ix_user_role_assignments_org_role",
            "organization_id",
            "role_id",
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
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

    membership: Mapped[OrganizationMembership] = relationship(
        back_populates="role_assignments",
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

    role: Mapped[Role] = relationship(
        back_populates="user_assignments",
        primaryjoin=(
            "and_("
            "Role.organization_id == UserRoleAssignment.organization_id, "
            "Role.id == foreign(UserRoleAssignment.role_id)"
            ")"
        ),
        overlaps="membership,role_assignments",
    )
