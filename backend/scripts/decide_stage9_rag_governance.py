"""Record an explicit human approval or revocation for a Stage 9 test chunk set.

The governance service validates the selected active human membership and its
facility-scoped documents.rag.approve / documents.rag.revoke permission.
This script never changes document contents, chunks, permissions, or roles.

Dry-run:
    uv run python scripts/decide_stage9_rag_governance.py \
      --action approve --chunk-set-id <UUID> --membership-id <UUID>

Apply:
    EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
      uv run python scripts/decide_stage9_rag_governance.py \
      --action approve --chunk-set-id <UUID> --membership-id <UUID> --apply
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from uuid import UUID

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings  # noqa: E402
from enterprise_flow_ai_api.models.documents.document_rag import DocumentChunkSet  # noqa: E402
from enterprise_flow_ai_api.models.identity.organization_membership import (  # noqa: E402
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.platform.organization import Organization  # noqa: E402
from enterprise_flow_ai_api.services.documents.document_retrieval_governance_service import (  # noqa: E402
    approve_document_retrieval,
    revoke_document_retrieval,
)

ORG_CODE = "NORTHSTAR"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--action", choices=("approve", "revoke"), required=True)
    parser.add_argument("--chunk-set-id", type=UUID, required=True)
    parser.add_argument("--membership-id", type=UUID, required=True)
    parser.add_argument("--reason", default=None)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if args.action == "revoke" and not (args.reason and args.reason.strip()):
        parser.error("--reason is required for revocation.")

    settings = get_settings()
    print(f"Target database: {settings.database_testdb_name}")
    print(f"Action: {args.action}")
    print(f"Chunk set: {args.chunk_set_id}")
    print(f"Human governor membership: {args.membership_id}")
    print("The governance service will enforce the active human and facility permission.")

    if not args.apply:
        print("DRY RUN — no database connection or mutation performed.")
        return 0
    if os.getenv("EF_ALLOW_STAGE9_TEST_DB_MUTATIONS") != "1":
        raise RuntimeError("Explicit opt-in required: EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1.")

    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")
    url = URL.create(
        "postgresql+psycopg",
        username=settings.migration_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            database = connection.execute(text("SELECT current_database()")).scalar_one()
            user = connection.execute(text("SELECT current_user")).scalar_one()
            read_only = connection.execute(text("SHOW transaction_read_only")).scalar_one()
        if database != settings.database_testdb_name or database == settings.database_name:
            raise RuntimeError("Refusing a governance mutation outside the isolated test database.")
        if user != settings.migration_user or read_only != "off":
            raise RuntimeError("Refusing unexpected database credentials or read-only target.")

        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            organization = db.scalar(select(Organization).where(Organization.code == ORG_CODE))
            if organization is None:
                raise RuntimeError("Northstar organization not found.")
            membership = db.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == organization.id,
                    OrganizationMembership.id == args.membership_id,
                    OrganizationMembership.status == "ACTIVE",
                    OrganizationMembership.user_id.is_not(None),
                    OrganizationMembership.service_principal_id.is_(None),
                )
            )
            if membership is None:
                raise RuntimeError("Selected membership is not an active human Northstar member.")
            chunk_set = db.scalar(
                select(DocumentChunkSet).where(
                    DocumentChunkSet.organization_id == organization.id,
                    DocumentChunkSet.id == args.chunk_set_id,
                )
            )
            if chunk_set is None:
                raise RuntimeError("The selected tenant-scoped chunk set was not found.")

            if args.action == "approve":
                decision = approve_document_retrieval(
                    db,
                    organization_id=organization.id,
                    chunk_set_id=chunk_set.id,
                    membership_id=membership.id,
                    reason=args.reason,
                )
            else:
                decision = revoke_document_retrieval(
                    db,
                    organization_id=organization.id,
                    chunk_set_id=chunk_set.id,
                    membership_id=membership.id,
                    reason=args.reason,
                )
            db.commit()
            print(
                f"Committed {decision.decision_type} decision "
                f"sequence {decision.decision_sequence} for {chunk_set.id}."
            )
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
