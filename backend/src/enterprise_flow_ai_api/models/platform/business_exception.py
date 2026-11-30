"""Shared business exception model for the platform schema."""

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
    event,
    func,
    inspect,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class BusinessException(Base):
    """Tenant-owned shared identity and lifecycle for business exceptions."""

    __tablename__ = "business_exceptions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "facility_id"],
            ["platform.facilities.organization_id", "platform.facilities.id"],
            name="fk_business_exceptions_org_facility",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "domain_code IN ('O2C', 'S2P', 'MQT')",
            name="domain_code",
        ),
        CheckConstraint(
            "severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')",
            name="severity",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')",
            name="status",
        ),
        CheckConstraint(
            "(status IN ('OPEN', 'IN_PROGRESS') AND resolved_at IS NULL) OR "
            "(status IN ('RESOLVED', 'CLOSED') AND resolved_at IS NOT NULL)",
            name="resolution_timestamp_consistent",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "id", "domain_code"),
        UniqueConstraint("organization_id", "exception_code"),
        Index(
            "ix_business_exceptions_org_domain",
            "organization_id",
            "domain_code",
        ),
        Index(
            "ix_business_exceptions_org_status",
            "organization_id",
            "status",
        ),
        Index(
            "ix_business_exceptions_org_severity",
            "organization_id",
            "severity",
        ),
        Index(
            "ix_business_exceptions_org_facility",
            "organization_id",
            "facility_id",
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

    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    exception_code: Mapped[str] = mapped_column(String(100), nullable=False)
    domain_code: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="OPEN",
        server_default=text("'OPEN'"),
    )

    source_system_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    source_record_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    source_record_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    correlation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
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


@event.listens_for(BusinessException, "before_update")
def _prevent_domain_code_change(mapper, connection, target):
    """Prevent changing an exception's domain after it has been persisted."""
    if inspect(target).attrs.domain_code.history.has_changes():
        raise ValueError("BusinessException domain_code is immutable.")


@event.listens_for(BusinessException, "before_delete")
def _prevent_business_exception_delete(mapper, connection, target):
    """Preserve business exceptions as historical records."""
    raise ValueError("BusinessException records cannot be physically deleted.")
