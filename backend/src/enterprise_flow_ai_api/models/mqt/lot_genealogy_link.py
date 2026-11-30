"""Lot genealogy association model for the MQT domain."""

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
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class LotGenealogyLink(Base):
    """Links a production batch to an input or output material lot."""

    __tablename__ = "lot_genealogy_links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "production_batch_reference_id"],
            [
                "mqt.production_batch_references.organization_id",
                "mqt.production_batch_references.id",
            ],
            name="fk_lot_genealogy_links_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "material_lot_reference_id"],
            [
                "mqt.material_lot_references.organization_id",
                "mqt.material_lot_references.id",
            ],
            name="fk_lot_genealogy_links_material_lot",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "recorded_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_lot_genealogy_links_recorder_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "production_batch_reference_id",
            "material_lot_reference_id",
            "relationship_type_code",
        ),
        CheckConstraint(
            "relationship_type_code IN ('INPUT_CONSUMPTION', 'OUTPUT_PRODUCTION')",
            name="relationship_type_code_valid",
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint(
            "length(trim(unit_of_measure_code)) > 0",
            name="unit_of_measure_code_nonblank",
        ),
        Index(
            "uq_lot_genealogy_links_output_lot",
            "organization_id",
            "material_lot_reference_id",
            unique=True,
            postgresql_where=text("relationship_type_code = 'OUTPUT_PRODUCTION'"),
        ),
        Index(
            "ix_lot_genealogy_links_org_batch_type",
            "organization_id",
            "production_batch_reference_id",
            "relationship_type_code",
        ),
        Index(
            "ix_lot_genealogy_links_org_lot_type",
            "organization_id",
            "material_lot_reference_id",
            "relationship_type_code",
        ),
        {"schema": "mqt"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    production_batch_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    material_lot_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    relationship_type_code: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_of_measure_code: Mapped[str] = mapped_column(String(20), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    recorded_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    source_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
