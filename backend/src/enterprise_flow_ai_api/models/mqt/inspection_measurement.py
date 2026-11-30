"""Inspection measurement model for the MQT domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class InspectionMeasurement(Base):
    """One measured test result belonging to a physical sample inspection."""

    __tablename__ = "inspection_measurements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "quality_inspection_id"],
            [
                "mqt.quality_inspections.organization_id",
                "mqt.quality_inspections.id",
            ],
            name="fk_inspection_measurements_inspection",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "measured_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_inspection_measurements_tester_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "quality_inspection_id",
            "measurement_sequence",
        ),
        CheckConstraint(
            "measurement_sequence > 0",
            name="measurement_sequence_positive",
        ),
        CheckConstraint(
            "requirement_scope_code IN ('INTERNAL', 'CUSTOMER')",
            name="requirement_scope_valid",
        ),
        CheckConstraint(
            "result_code IN ('PASS', 'FAIL')",
            name="result_code_valid",
        ),
        CheckConstraint(
            "(result_value_numeric IS NOT NULL) <> (result_value_text IS NOT NULL)",
            name="exactly_one_result_value",
        ),
        Index(
            "ix_inspection_measurements_org_inspection_result",
            "organization_id",
            "quality_inspection_id",
            "result_code",
        ),
        Index(
            "ix_inspection_measurements_org_code",
            "organization_id",
            "measurement_code",
        ),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    quality_inspection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    measurement_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    measurement_code: Mapped[str] = mapped_column(String(100), nullable=False)
    measurement_name: Mapped[str] = mapped_column(String(255), nullable=False)
    requirement_scope_code: Mapped[str] = mapped_column(String(30), nullable=False)
    test_method_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    result_value_numeric: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    result_value_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    unit_of_measure_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    result_code: Mapped[str] = mapped_column(String(30), nullable=False)
    measured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    measured_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    requirement_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
