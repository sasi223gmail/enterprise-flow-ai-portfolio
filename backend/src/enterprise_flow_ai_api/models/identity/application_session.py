"""EnterpriseFlow application session persistence model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class ApplicationSession(Base):
    """Represents an authenticated EnterpriseFlow browser session."""

    __tablename__ = "application_sessions"
    __table_args__ = (
        CheckConstraint(
            "revocation_reason IS NULL OR revoked_at IS NOT NULL",
            name="revocation_reason_requires_revocation",
        ),
        Index(
            "uq_application_sessions_session_id_hash",
            "session_id_hash",
            unique=True,
        ),
        Index(
            "ix_application_sessions_user_id",
            "user_id",
        ),
        Index(
            "ix_application_sessions_idle_expires_at",
            "idle_expires_at",
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "identity.users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    session_id_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    csrf_token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    idle_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    absolute_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revocation_reason: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
