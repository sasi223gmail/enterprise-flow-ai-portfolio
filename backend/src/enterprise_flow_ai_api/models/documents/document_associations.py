"""Typed document associations to shared business and workflow records."""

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
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class _DocumentAssociationMixin:
    """Shared columns for typed, tenant-scoped document associations."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform.organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    document_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    purpose: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
        server_default=text("'ACTIVE'"),
    )

    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    archived_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    archive_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


def _document_association_table_args(
    *,
    table_name: str,
    target_column: str,
    target_table: str,
) -> tuple:
    """Build common tenant, version, lifecycle, and uniqueness constraints."""

    return (
        ForeignKeyConstraint(
            ["organization_id", "document_id"],
            [
                "documents.documents.organization_id",
                "documents.documents.id",
            ],
            name=f"fk_{table_name}_org_document",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id", "document_version_id"],
            [
                "documents.document_versions.organization_id",
                "documents.document_versions.document_id",
                "documents.document_versions.id",
            ],
            name=f"fk_{table_name}_org_document_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", target_column],
            [
                f"{target_table}.organization_id",
                f"{target_table}.id",
            ],
            name=f"fk_{table_name}_org_target",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="status",
        ),
        CheckConstraint(
            "("
            "status = 'ACTIVE' "
            "AND archived_at IS NULL "
            "AND archived_by_user_id IS NULL "
            "AND archive_reason IS NULL"
            ") OR (status = 'ARCHIVED' AND archived_at IS NOT NULL)",
            name="archive_state_consistent",
        ),
        UniqueConstraint("organization_id", "id"),
        Index(
            f"ix_{table_name}_org_document",
            "organization_id",
            "document_id",
        ),
        Index(
            f"ix_{table_name}_org_target",
            "organization_id",
            target_column,
        ),
        Index(
            f"uq_{table_name}_active_link",
            "organization_id",
            "document_id",
            target_column,
            "purpose",
            "document_version_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
            postgresql_nulls_not_distinct=True,
        ),
        {"schema": "documents"},
    )


class DocumentBusinessException(_DocumentAssociationMixin, Base):
    """Associates a document or version with a business exception."""

    __tablename__ = "document_business_exceptions"
    __table_args__ = _document_association_table_args(
        table_name="document_business_exceptions",
        target_column="business_exception_id",
        target_table="platform.business_exceptions",
    )

    business_exception_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )


class DocumentWorkflowInstance(_DocumentAssociationMixin, Base):
    """Associates a document or version with a workflow instance."""

    __tablename__ = "document_workflow_instances"
    __table_args__ = _document_association_table_args(
        table_name="document_workflow_instances",
        target_column="workflow_instance_id",
        target_table="workflow.workflow_instances",
    )

    workflow_instance_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )


class DocumentWorkflowTask(_DocumentAssociationMixin, Base):
    """Associates a document or version with a workflow task."""

    __tablename__ = "document_workflow_tasks"
    __table_args__ = _document_association_table_args(
        table_name="document_workflow_tasks",
        target_column="workflow_task_id",
        target_table="workflow.workflow_tasks",
    )

    workflow_task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )


class DocumentApprovalRequest(_DocumentAssociationMixin, Base):
    """Pins an exact document version as evidence for an approval request."""

    __tablename__ = "document_approval_requests"
    __table_args__ = _document_association_table_args(
        table_name="document_approval_requests",
        target_column="approval_request_id",
        target_table="workflow.approval_requests",
    )

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    approval_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )



class DocumentProductionBatch(_DocumentAssociationMixin, Base):
    """Associates an exact document version with a production batch.

    COAs use purpose='COA'. Other batch quality documents may use their own
    explicit purpose; retrieval still requires an approved embedded chunk set.
    """

    __tablename__ = "document_production_batches"
    __table_args__ = _document_association_table_args(
        table_name="document_production_batches",
        target_column="production_batch_reference_id",
        target_table="mqt.production_batch_references",
    )

    production_batch_reference_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
