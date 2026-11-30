"""Reconciliation result to business object association ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKeyConstraint,
    Index,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class ReconciliationResultObject(Base):
    """Associates a reconciliation result with a business object reference."""

    __tablename__ = "reconciliation_result_objects"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "reconciliation_result_id"],
            [
                "workflow.reconciliation_results.organization_id",
                "workflow.reconciliation_results.id",
            ],
            name="fk_reconciliation_result_objects_result",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
            name="fk_reconciliation_result_objects_business_object",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_reconciliation_result_objects_business_object",
            "organization_id",
            "business_object_reference_id",
        ),
        {"schema": "workflow"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )
    reconciliation_result_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )
    business_object_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
