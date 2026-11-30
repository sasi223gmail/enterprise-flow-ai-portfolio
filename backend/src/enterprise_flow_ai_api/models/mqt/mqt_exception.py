"""Manufacturing Quality and Traceability business exception extension."""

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


class MQTException(Base):
    """MQT-specific extension of a shared business exception."""

    __tablename__ = "mqt_exceptions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "id", "domain_code"],
            [
                "platform.business_exceptions.organization_id",
                "platform.business_exceptions.id",
                "platform.business_exceptions.domain_code",
            ],
            name="fk_mqt_exceptions_business_exception",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "domain_code = 'MQT'",
            name="domain_code",
        ),
        UniqueConstraint("organization_id", "id"),
        {"schema": "mqt"},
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
        default="MQT",
        server_default=text("'MQT'"),
    )


@event.listens_for(MQTException, "before_delete")
def _prevent_mqt_exception_delete(mapper, connection, target):
    """Preserve domain exception extensions as historical records."""
    raise ValueError("MQTException records cannot be physically deleted.")
