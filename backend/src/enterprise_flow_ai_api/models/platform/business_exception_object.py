"""Association between business exceptions and business-object references."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class BusinessExceptionObject(Base):
    """Tenant-aware association between an exception and a business object."""

    __tablename__ = "business_exception_objects"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "business_exception_id"],
            [
                "platform.business_exceptions.organization_id",
                "platform.business_exceptions.id",
            ],
            name="fk_business_exception_objects_exception",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_business_exception_objects_object_reference",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_business_exception_objects_primary",
            "organization_id",
            "business_exception_id",
            unique=True,
            postgresql_where=text("is_primary IS TRUE"),
        ),
        Index(
            "ix_business_exception_objects_org_object",
            "organization_id",
            "business_object_reference_id",
        ),
        {"schema": "platform"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    business_exception_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    business_object_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
