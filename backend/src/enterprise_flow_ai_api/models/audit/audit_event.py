"""Append-only audit event model."""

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
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from enterprise_flow_ai_api.db.session import Base

if TYPE_CHECKING:
    from enterprise_flow_ai_api.models.identity.user import User


class AuditEvent(Base):
    """Records an auditable business, AI, or system event."""

    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(
            "actor_type IN ('HUMAN', 'AI_AGENT', 'SYSTEM')",
            name="actor_type",
        ),
        CheckConstraint(
            """
            (
                actor_type = 'HUMAN'
                AND actor_user_id IS NOT NULL
                AND actor_identifier IS NULL
            )
            OR
            (
                actor_type IN ('AI_AGENT', 'SYSTEM')
                AND actor_user_id IS NULL
                AND actor_identifier IS NOT NULL
            )
            """,
            name="actor_identity",
        ),
        CheckConstraint(
            "outcome IN ('SUCCESS', 'FAILURE', 'DENIED')",
            name="outcome",
        ),
        CheckConstraint(
            "facility_id IS NULL OR organization_id IS NOT NULL",
            name="facility_requires_organization",
        ),
        CheckConstraint(
            "jsonb_typeof(event_metadata) = 'object'",
            name="event_metadata_object",
        ),
        ForeignKeyConstraint(
            ["organization_id", "facility_id"],
            ["platform.facilities.organization_id", "platform.facilities.id"],
            name="fk_audit_events_org_facility",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_audit_events_org_occurred_at",
            "organization_id",
            "occurred_at",
        ),
        Index(
            "ix_audit_events_org_facility",
            "organization_id",
            "facility_id",
            postgresql_where=text("facility_id IS NOT NULL"),
        ),
        Index(
            "ix_audit_events_facility_occurred_at",
            "facility_id",
            "occurred_at",
        ),
        Index(
            "ix_audit_events_actor_user_occurred_at",
            "actor_user_id",
            "occurred_at",
        ),
        Index(
            "ix_audit_events_target",
            "target_type",
            "target_id",
        ),
        Index("ix_audit_events_correlation_id", "correlation_id"),
        Index("ix_audit_events_causation_id", "causation_id"),
        {"schema": "audit"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "platform.organizations.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    actor_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "identity.users.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    actor_identifier: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    target_type: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    target_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    correlation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    causation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "audit.audit_events.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    outcome: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    before_state_ref: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    after_state_ref: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    event_metadata: Mapped[dict[str, object]] = mapped_column(
        "event_metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    actor_user: Mapped[User | None] = relationship()

    caused_by: Mapped[AuditEvent | None] = relationship(
        remote_side="AuditEvent.id",
        back_populates="caused_events",
    )

    caused_events: Mapped[list[AuditEvent]] = relationship(
        back_populates="caused_by",
    )
