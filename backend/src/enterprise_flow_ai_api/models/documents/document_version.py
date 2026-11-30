"""Immutable document-version metadata for the documents schema."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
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
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class DocumentVersion(Base):
    """Immutable metadata identifying one stored version of a document."""

    __tablename__ = "document_versions"
    __table_args__ = (
        CheckConstraint(
            "version_number > 0",
            name="version_number_positive",
        ),
        CheckConstraint(
            "size_bytes >= 0",
            name="size_bytes_nonnegative",
        ),
        CheckConstraint(
            "length(sha256) = 64",
            name="sha256_length",
        ),
        CheckConstraint(
            "status IN ("
            "'PENDING_SCAN', 'AVAILABLE', 'QUARANTINED', "
            "'REJECTED', 'DISPOSAL_PENDING', 'DISPOSED'"
            ")",
            name="status",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id"],
            [
                "documents.documents.organization_id",
                "documents.documents.id",
            ],
            name="fk_document_versions_org_document",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "uploaded_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
            name="fk_document_versions_uploader_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "document_id", "id"),
        UniqueConstraint(
            "organization_id",
            "document_id",
            "version_number",
        ),
        UniqueConstraint("storage_provider", "storage_key"),
        Index(
            "ix_document_versions_org_document_status",
            "organization_id",
            "document_id",
            "status",
        ),
        Index(
            "ix_document_versions_org_created_at",
            "organization_id",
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

    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    storage_provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    storage_key: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )

    original_filename: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    media_type: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="PENDING_SCAN",
        server_default=text("'PENDING_SCAN'"),
    )

    uploaded_by_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
