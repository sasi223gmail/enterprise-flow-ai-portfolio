"""Versioned workflow definition model for the workflow schema."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from enterprise_flow_ai_api.db.session import Base

if TYPE_CHECKING:
    from enterprise_flow_ai_api.models.workflow.workflow_definition import (
        WorkflowDefinition,
    )


class WorkflowDefinitionVersion(Base):
    """A versioned configuration snapshot of a workflow definition."""

    __tablename__ = "workflow_definition_versions"
    __table_args__ = (
        CheckConstraint(
            "version_number > 0",
            name="version_number_positive",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'RETIRED')",
            name="status",
        ),
        CheckConstraint(
            "(status = 'DRAFT' AND published_at IS NULL) OR "
            "(status IN ('PUBLISHED', 'RETIRED') AND published_at IS NOT NULL)",
            name="publication_timestamp_consistent",
        ),
        ForeignKeyConstraint(
            ["organization_id", "workflow_definition_id"],
            [
                "workflow.workflow_definitions.organization_id",
                "workflow.workflow_definitions.id",
            ],
            name="fk_workflow_definition_versions_org_definition",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "created_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_workflow_definition_versions_creator_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint(
            "organization_id",
            "workflow_definition_id",
            "version_number",
        ),
        UniqueConstraint(
            "organization_id",
            "workflow_definition_id",
            "id",
        ),
        Index(
            "ix_workflow_definition_versions_org_definition_status",
            "organization_id",
            "workflow_definition_id",
            "status",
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
        ForeignKey(
            "platform.organizations.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    workflow_definition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    definition_data: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="DRAFT",
        server_default=text("'DRAFT'"),
    )

    created_by_membership_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    workflow_definition: Mapped[WorkflowDefinition] = relationship(
        back_populates="versions",
    )
