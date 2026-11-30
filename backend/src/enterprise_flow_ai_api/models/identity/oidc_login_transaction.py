"""OIDC login transaction persistence model."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class OIDCLoginTransaction(Base):
    """Tracks one pending OIDC authorization attempt per browser."""

    __tablename__ = "oidc_login_transactions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'CONSUMED', 'SUPERSEDED')",
            name="status",
        ),
        Index(
            "uq_oidc_login_transactions_browser_pending",
            "browser_binding_hash",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
        Index(
            "uq_oidc_login_transactions_state_hash",
            "state_hash",
            unique=True,
        ),
        Index(
            "ix_oidc_login_transactions_expires_at",
            "expires_at",
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    browser_binding_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    state_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    nonce_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    pkce_verifier_encrypted: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
