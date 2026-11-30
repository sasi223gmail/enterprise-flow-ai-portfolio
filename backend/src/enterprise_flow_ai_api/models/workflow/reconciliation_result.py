"""Reconciliation result ORM model."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class ReconciliationResult(Base):
    """Stores the immutable outcome and evidence for one reconciliation check."""

    __tablename__ = "reconciliation_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "reconciliation_run_id"],
            [
                "workflow.reconciliation_runs.organization_id",
                "workflow.reconciliation_runs.id",
            ],
            name="fk_reconciliation_results_run",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_reconciliation_results_org_id",
        ),
        CheckConstraint(
            "outcome IN ('PASSED', 'FAILED', 'INCOMPLETE', 'ERROR', 'REVIEW_REQUIRED')",
            name="ck_reconciliation_results_outcome",
        ),
        CheckConstraint(
            "reason_code IN "
            "('MATCHED', 'AMOUNT_MISMATCH', 'QUANTITY_MISMATCH', "
            "'IDENTITY_MISMATCH', 'MISSING_SOURCE_RECORD', "
            "'MISSING_REQUIRED_DATA', 'DUPLICATE_RECORD', "
            "'CURRENCY_MISMATCH', 'POLICY_VIOLATION', "
            "'AMBIGUOUS_MATCH', 'TECHNICAL_ERROR', 'OTHER')",
            name="ck_reconciliation_results_reason_code",
        ),
        CheckConstraint(
            "exception_category_code IS NULL OR exception_category_code IN "
            "('WEIGHT_VARIANCE', 'PRODUCT_MISMATCH', "
            "'CUSTOMER_DATA_ERROR', 'PRICING_VARIANCE', "
            "'QUANTITY_VARIANCE', 'DOCUMENT_MISMATCH', "
            "'DATE_VARIANCE', 'OTHER')",
            name="ck_reconciliation_results_exception_category",
        ),
        Index(
            "ix_reconciliation_results_run",
            "organization_id",
            "reconciliation_run_id",
        ),
        Index(
            "ix_reconciliation_results_run_outcome",
            "organization_id",
            "reconciliation_run_id",
            "outcome",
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
        nullable=False,
    )
    reconciliation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    check_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    outcome: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )
    reason_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    exception_category_code: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )
    reason_details: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
    )
    evidence_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
