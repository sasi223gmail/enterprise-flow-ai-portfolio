"""Explicitly assign the pre-provisioned document-governor role in test DB.

The bootstrap script creates QUALITY_DOCUMENT_GOVERNOR and its two permission
mappings but intentionally leaves it unassigned. This command requires an
explicit human membership and facility and never changes another role.

Dry-run:
    uv run python scripts/assign_stage9_test_governor.py --membership-id <UUID>

Apply:
    EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
      uv run python scripts/assign_stage9_test_governor.py \
      --membership-id <UUID> --apply
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from uuid import UUID

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings  # noqa: E402
from enterprise_flow_ai_api.core.permission_catalog import (  # noqa: E402
    DOCUMENTS_RAG_APPROVE,
    DOCUMENTS_RAG_REVOKE,
)
from enterprise_flow_ai_api.models.identity.organization_membership import (  # noqa: E402
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.permission import Permission  # noqa: E402
from enterprise_flow_ai_api.models.identity.role import Role  # noqa: E402
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission  # noqa: E402
from enterprise_flow_ai_api.models.identity.user_role_assignment import (  # noqa: E402
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform.facility import Facility  # noqa: E402
from enterprise_flow_ai_api.models.platform.organization import Organization  # noqa: E402

ORG_CODE = "NORTHSTAR"
ROLE_CODE = "QUALITY_DOCUMENT_GOVERNOR"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--membership-id", required=True, type=UUID)
    parser.add_argument("--facility-code", default="MIAMI")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    print(f"Target database: {settings.database_testdb_name}")
    print(f"Human membership: {args.membership_id}")
    print(f"Facility scope: {args.facility_code}")
    print(f"Existing role to assign: {ROLE_CODE}")
    print("Permissions: documents.rag.approve, documents.rag.revoke")
    print("No existing role mappings or assignments will be changed.")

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
            raise RuntimeError("Refusing to assign a role outside the isolated test database.")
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
            facility = db.scalar(
                select(Facility).where(
                    Facility.organization_id == organization.id,
                    Facility.code == args.facility_code,
                    Facility.status == "ACTIVE",
                )
            )
            if facility is None:
                raise RuntimeError(f"Active facility {args.facility_code} not found.")
            role = db.scalar(
                select(Role).where(
                    Role.organization_id == organization.id,
                    Role.code == ROLE_CODE,
                    Role.status == "ACTIVE",
                )
            )
            if role is None:
                raise RuntimeError(
                    "QUALITY_DOCUMENT_GOVERNOR is not provisioned. "
                    "Run the confirmed identity bootstrap first."
                )

            for definition in (DOCUMENTS_RAG_APPROVE, DOCUMENTS_RAG_REVOKE):
                permission = db.scalar(
                    select(Permission).where(
                        Permission.code == definition.code,
                        Permission.status == "ACTIVE",
                    )
                )
                if permission is None:
                    raise RuntimeError(f"Active permission {definition.code} is missing.")
                mapping = db.get(RolePermission, (role.id, permission.id))
                if mapping is None:
                    raise RuntimeError(
                        f"Governor role is missing the {definition.code} mapping."
                    )

            existing = db.scalars(
                select(UserRoleAssignment).where(
                    UserRoleAssignment.organization_id == organization.id,
                    UserRoleAssignment.membership_id == membership.id,
                    UserRoleAssignment.role_id == role.id,
                    UserRoleAssignment.status == "ACTIVE",
                )
            ).all()
            if existing:
                if any(item.facility_id != facility.id for item in existing):
                    raise RuntimeError(
                        "An active governor assignment exists at a different scope; "
                        "refusing to broaden or rewrite access."
                    )
                print("The exact facility-scoped governor assignment already exists.")
                return 0

            db.add(
                UserRoleAssignment(
                    organization_id=organization.id,
                    membership_id=membership.id,
                    role_id=role.id,
                    facility_id=facility.id,
                    status="ACTIVE",
                )
            )
            db.commit()
        print("QUALITY_DOCUMENT_GOVERNOR assigned at the requested test facility.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
