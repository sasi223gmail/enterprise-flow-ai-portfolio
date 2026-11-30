"""Source-to-Pay business exception extension model."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprise_flow_ai_api.db.session import Base


class S2PException(Base):
    """S2P-specific extension of a shared business exception."""

    __tablename__ = "s2p_exceptions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "id", "domain_code"],
            [
                "platform.business_exceptions.organization_id",
                "platform.business_exceptions.id",
                "platform.business_exceptions.domain_code",
            ],
            name="fk_s2p_exceptions_business_exception",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "domain_code = 'S2P'",
            name="domain_code",
        ),
        UniqueConstraint("organization_id", "id"),
        {"schema": "s2p"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )
    domain_code: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="S2P",
        server_default=text("'S2P'"),
    )


@event.listens_for(S2PException, "before_delete")
def _prevent_s2p_exception_delete(mapper, connection, target):
    """Preserve domain exception extensions as historical records."""
    raise ValueError("S2PException records cannot be physically deleted.")
