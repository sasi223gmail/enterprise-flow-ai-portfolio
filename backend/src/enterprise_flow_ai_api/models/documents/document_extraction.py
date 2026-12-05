"""Document extraction attempt metadata for the documents schema."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class DocumentExtraction(Base):
    """One profile-specific extraction attempt for an exact document version."""

    __tablename__ = "document_extractions"
    __table_args__ = (
        CheckConstraint(
            "attempt_number > 0",
            name="attempt_number_positive",
        ),
        CheckConstraint(
            "status IN ("
            "'PENDING', 'RUNNING', 'SUCCEEDED', "
            "'PARTIAL', 'FAILED', 'CANCELLED'"
            ")",
            name="status",
        ),
        CheckConstraint(
            "claim_generation >= 0",
            name="claim_generation_nonnegative",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id", "document_version_id"],
            [
                "documents.document_versions.organization_id",
                "documents.document_versions.document_id",
                "documents.document_versions.id",
            ],
            name="fk_document_extractions_org_document_version",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "requested_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_document_extractions_requester_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "idempotency_key"),
        UniqueConstraint(
            "organization_id",
            "document_version_id",
            "extraction_profile",
            "attempt_number",
        ),
        UniqueConstraint(
            "organization_id",
            "document_version_id",
            "id",
        ),
        Index(
            "ix_document_extractions_org_version_profile_status",
            "organization_id",
            "document_version_id",
            "extraction_profile",
            "status",
        ),
        Index(
            "ix_document_extractions_org_created_at",
            "organization_id",
            "created_at",
        ),
        Index(
            "ix_document_extractions_status_lease_created",
            "status",
            "lease_expires_at",
            "created_at",
        ),
        {"schema": "documents"},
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

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )

    extraction_profile: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    request_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    worker_id: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    claim_generation: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    requested_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    provider: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    model_name: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    prompt_version: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    schema_version: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    result_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    validation_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    extracted_text_storage_key: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )

    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
