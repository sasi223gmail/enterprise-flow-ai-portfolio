"""Order-to-Cash business exception extension model."""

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


class O2CException(Base):
    """O2C-specific extension of a shared business exception."""

    __tablename__ = "o2c_exceptions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "id", "domain_code"],
            [
                "platform.business_exceptions.organization_id",
                "platform.business_exceptions.id",
                "platform.business_exceptions.domain_code",
            ],
            name="fk_o2c_exceptions_business_exception",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "domain_code = 'O2C'",
            name="domain_code",
        ),
        UniqueConstraint("organization_id", "id"),
        {"schema": "o2c"},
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
        default="O2C",
        server_default=text("'O2C'"),
    )


@event.listens_for(O2CException, "before_delete")
def _prevent_o2c_exception_delete(mapper, connection, target):
    """Preserve domain exception extensions as historical records."""
    raise ValueError("O2CException records cannot be physically deleted.")
