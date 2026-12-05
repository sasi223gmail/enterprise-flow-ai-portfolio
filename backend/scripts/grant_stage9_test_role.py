"""Explicitly grant one human a facility-scoped Stage 9 test role.

This is an opt-in test-only mutation. It creates a dedicated role rather than
modifying QUALITY_VIEWER or any existing production role. The selected human
receives retrieval, approval, and revocation permissions at one facility.

Dry-run:
    uv run python scripts/grant_stage9_test_role.py --membership-id <UUID>

Apply:
    EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
      uv run python scripts/grant_stage9_test_role.py \
      --membership-id <UUID> --apply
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

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.core.permission_catalog import (
    QUALITY_INSPECTIONS_READ,
    DOCUMENTS_RAG_APPROVE,
    DOCUMENTS_RAG_RETRIEVE,
    DOCUMENTS_RAG_REVOKE,
)
from enterprise_flow_ai_api.models.identity.organization_membership import OrganizationMembership
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.user_role_assignment import UserRoleAssignment
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization

ORG_CODE = "NORTHSTAR"
ROLE_CODE = "STAGE9_RAG_TEST_OPERATOR"
ROLE_NAME = "Stage 9 RAG Test Operator"


def test_database_url():
    settings = get_settings()
    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")
    return URL.create(
        "postgresql+psycopg",
        username=settings.migration_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )


def validate_connection(engine):
    settings = get_settings()
    with engine.connect() as connection:
        database = connection.execute(text("SELECT current_database()")).scalar_one()
        user = connection.execute(text("SELECT current_user")).scalar_one()
        read_only = connection.execute(text("SHOW transaction_read_only")).scalar_one()
    if database != settings.database_testdb_name or database == settings.database_name:
        raise RuntimeError("Refusing to grant permissions outside the isolated test database.")
    if user != settings.migration_user:
        raise RuntimeError("Refusing an unexpected database user.")
    if read_only != "off":
        raise RuntimeError("The isolated test database is read-only.")


def apply_grant(db: Session, membership_id: UUID, facility_code: str) -> None:
    organization = db.scalar(select(Organization).where(Organization.code == ORG_CODE))
    if organization is None:
        raise RuntimeError(f"Organization {ORG_CODE} was not found.")

    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization.id,
            OrganizationMembership.id == membership_id,
            OrganizationMembership.status == "ACTIVE",
            OrganizationMembership.user_id.is_not(None),
            OrganizationMembership.service_principal_id.is_(None),
        )
    )
    if membership is None:
        raise RuntimeError("The selected membership is not an active human Northstar member.")

    facility = db.scalar(
        select(Facility).where(
            Facility.organization_id == organization.id,
            Facility.code == facility_code,
            Facility.status == "ACTIVE",
        )
    )
    if facility is None:
        raise RuntimeError(f"Active facility {facility_code} was not found.")

    definitions = (
        QUALITY_INSPECTIONS_READ,
        DOCUMENTS_RAG_RETRIEVE,
        DOCUMENTS_RAG_APPROVE,
        DOCUMENTS_RAG_REVOKE,
    )
    permission_rows = []
    for definition in definitions:
        permission = db.scalar(
            select(Permission).where(Permission.code == definition.code)
        )
        if permission is None:
            permission = Permission(
                code=definition.code,
                name=definition.name,
                description=definition.description,
                status="ACTIVE",
            )
            db.add(permission)
            db.flush()
        elif permission.status != "ACTIVE":
            raise RuntimeError(
                f"Permission {definition.code} is inactive; refusing automatic reactivation."
            )
        permission_rows.append(permission)

    role = db.scalar(
        select(Role).where(
            Role.organization_id == organization.id,
            Role.code == ROLE_CODE,
        )
    )
    if role is None:
        role = Role(
            organization_id=organization.id,
            code=ROLE_CODE,
            name=ROLE_NAME,
            description=(
                "Test-only facility-scoped role for Stage 9 RAG end-to-end validation. "
                "Do not use as a production role."
            ),
            status="ACTIVE",
        )
        db.add(role)
        db.flush()
    elif role.status != "ACTIVE":
        raise RuntimeError("The Stage 9 test role exists but is inactive.")

    for permission in permission_rows:
        existing = db.get(RolePermission, (role.id, permission.id))
        if existing is None:
            db.add(
                RolePermission(
                    organization_id=organization.id,
                    role_id=role.id,
                    permission_id=permission.id,
                )
            )

    assignments = db.scalars(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == organization.id,
            UserRoleAssignment.membership_id == membership.id,
            UserRoleAssignment.role_id == role.id,
            UserRoleAssignment.status == "ACTIVE",
        )
    ).all()
    if assignments:
        if any(assignment.facility_id != facility.id for assignment in assignments):
            raise RuntimeError(
                "An active Stage 9 test-role assignment already exists at a different "
                "scope; refusing to broaden or rewrite it."
            )
    else:
        db.add(
            UserRoleAssignment(
                organization_id=organization.id,
                membership_id=membership.id,
                role_id=role.id,
                facility_id=facility.id,
                status="ACTIVE",
            )
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--membership-id", required=True, type=UUID)
    parser.add_argument("--facility-code", default="MIAMI")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    print(f"Target: {get_settings().database_testdb_name}")
    print(f"Human membership: {args.membership_id}")
    print(f"Facility scope: {args.facility_code}")
    print(f"Dedicated role: {ROLE_CODE}")
    print(
        "Permissions: read MQT samples; retrieve, approve, and revoke "
        "MQT quality documents"
    )
    print("Existing roles and assignments are not modified.")

    if not args.apply:
        print("DRY RUN — no database connection or mutation performed.")
        return 0
    if os.getenv("EF_ALLOW_STAGE9_TEST_DB_MUTATIONS") != "1":
        raise RuntimeError("Explicit opt-in required: EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1.")

    engine = create_engine(test_database_url(), pool_pre_ping=True)
    try:
        validate_connection(engine)
        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            apply_grant(db, args.membership_id, args.facility_code)
            db.commit()
        print("Stage 9 test role and facility-scoped assignment committed.")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
