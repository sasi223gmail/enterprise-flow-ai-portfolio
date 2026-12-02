"""Organization-scoped employee profile model."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class EmployeeProfile(Base):
    """Workforce profile, independent of application authentication."""

    __tablename__ = "employee_profiles"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_employee_profiles_organization_id",
        ),
        UniqueConstraint(
            "organization_id",
            "employee_number",
            name="uq_employee_profiles_org_employee_number",
        ),
        UniqueConstraint(
            "organization_id",
            "user_id",
            name="uq_employee_profiles_org_user",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["platform.organizations.id"],
            name="fk_employee_profiles_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["user_id"],
            ["identity.users.id"],
            name="fk_employee_profiles_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "primary_facility_id"],
            ["platform.facilities.organization_id", "platform.facilities.id"],
            name="fk_employee_profiles_primary_facility",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "manager_employee_id"],
            [
                "identity.employee_profiles.organization_id",
                "identity.employee_profiles.id",
            ],
            name="fk_employee_profiles_manager",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "employment_status IN ('ACTIVE', 'INACTIVE', 'TERMINATED')",
            name="employment_status",
        ),
        CheckConstraint(
            "manager_employee_id IS NULL OR manager_employee_id <> id",
            name="manager_not_self",
        ),
        CheckConstraint(
            "termination_date IS NULL OR hire_date IS NULL "
            "OR termination_date >= hire_date",
            name="valid_employment_dates",
        ),
        Index(
            "ix_employee_profiles_org_department",
            "organization_id",
            "department_code",
        ),
        Index(
            "ix_employee_profiles_org_facility",
            "organization_id",
            "primary_facility_id",
        ),
        Index(
            "ix_employee_profiles_org_manager",
            "organization_id",
            "manager_employee_id",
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

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    employee_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    first_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    last_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    department_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    job_title: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    employment_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
    )

    hire_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    termination_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    primary_facility_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    manager_employee_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    shift_code: Mapped[str | None] = mapped_column(
        String(30),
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
