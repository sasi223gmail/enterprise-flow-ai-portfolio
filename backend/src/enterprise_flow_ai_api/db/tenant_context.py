"""Transaction-local PostgreSQL organization context for RLS."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_organization_context(db: Session, organization_id: UUID) -> None:
    """Set the tenant for the current transaction.

    PostgreSQL SET LOCAL semantics are deliberate: commit, rollback, or pool
    return clears the value, preventing one request/worker tenant leaking into
    another pooled connection. Call only after server-side authorization.
    """
    db.info["organization_id"] = str(organization_id)
    db.execute(
        text("SELECT set_config('app.organization_id', :organization_id, true)"),
        {"organization_id": str(organization_id)},
    )
