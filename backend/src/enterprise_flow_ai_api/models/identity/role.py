"""Tenant-owned application role model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from enterprise_flow_ai_api.db.session import Base

if TYPE_CHECKING:
    from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
    from enterprise_flow_ai_api.models.identity.user_role_assignment import (
        UserRoleAssignment,
    )
    from enterprise_flow_ai_api.models.platform.organization import Organization


class Role(Base):
    """A standard role managed centrally by EnterpriseFlow AI."""

    __tablename__ = "roles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id"],
            ["platform.organizations.id"],
            name="fk_roles_organization",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_roles_organization_id",
        ),
        UniqueConstraint(
            "organization_id",
            "code",
            name="uq_roles_organization_code",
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
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    organization: Mapped[Organization] = relationship(
        back_populates="roles",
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

    role_permissions: Mapped[list[RolePermission]] = relationship(
        back_populates="role",
    )

    user_assignments: Mapped[list[UserRoleAssignment]] = relationship(
        back_populates="role",
        primaryjoin=(
            "and_("
            "Role.organization_id == UserRoleAssignment.organization_id, "
            "Role.id == foreign(UserRoleAssignment.role_id)"
            ")"
        ),
        overlaps="role_assignments",
    )
