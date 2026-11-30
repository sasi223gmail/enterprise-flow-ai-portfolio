"""Role-to-permission association model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from enterprise_flow_ai_api.db.session import Base

if TYPE_CHECKING:
    from enterprise_flow_ai_api.models.identity.permission import Permission
    from enterprise_flow_ai_api.models.identity.role import Role


class RolePermission(Base):
    """Associates a centrally managed role with a permission."""

    __tablename__ = "role_permissions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "role_id"],
            ["identity.roles.organization_id", "identity.roles.id"],
            name="fk_role_permissions_org_role",
            ondelete="RESTRICT",
        ),
        Index("ix_role_permissions_permission_id", "permission_id"),
        {"schema": "identity"},
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    permission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity.permissions.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    role: Mapped[Role] = relationship(back_populates="role_permissions")

    permission: Mapped[Permission] = relationship(
        back_populates="role_permissions",
    )
