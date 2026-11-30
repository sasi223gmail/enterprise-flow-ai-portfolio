"""Reusable external business-object identity model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class BusinessObjectReference(Base):
    """Tenant-owned identity for an external business object."""

    __tablename__ = "business_object_references"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "source_system_code",
            "object_type_code",
            "external_record_id",
        ),
        Index(
            "ix_business_object_references_org_source",
            "organization_id",
            "source_system_code",
        ),
        Index(
            "ix_business_object_references_org_type",
            "organization_id",
            "object_type_code",
        ),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform.organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )

    source_system_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    object_type_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    external_record_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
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
