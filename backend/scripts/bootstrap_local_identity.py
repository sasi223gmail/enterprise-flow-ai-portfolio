"""Provision the initial local Northstar QUALITY_VIEWER identity.

Do not use this script for additional Entra identities: it assigns QUALITY_VIEWER.
Use link_stage9_test_governor_identity.py for the separate Stage 9 governor identity.
"""

import argparse
import os
from getpass import getpass

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.core.permission_catalog import (
    DOCUMENTS_RAG_APPROVE,
    DOCUMENTS_RAG_RETRIEVE,
    DOCUMENTS_RAG_REVOKE,
    QUALITY_CUSTOMERS_READ,
    QUALITY_INSPECTIONS_READ,
)
from enterprise_flow_ai_api.db.session import SessionLocal, engine
from enterprise_flow_ai_api.models.identity import (
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
    User,
    UserIdentityLink,
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform import Facility, Organization

ORG_CODE = "NORTHSTAR"
ORG_NAME = "Northstar Chocolate Manufacturing Group"
FACILITY_CODE = "MIAMI"
FACILITY_NAME = "Northstar Chocolate Manufacturing Plant — Miami"
ROLE_CODE = "QUALITY_VIEWER"
ROLE_NAME = "Quality Viewer"
GOVERNOR_ROLE_CODE = "QUALITY_DOCUMENT_GOVERNOR"
GOVERNOR_ROLE_NAME = "Quality Document Governor"
CUSTOMER_ROLE_CODE = "QUALITY_CUSTOMER_VIEWER"
CUSTOMER_ROLE_NAME = "Quality Customer Catalogue Viewer"
PROVIDER = "MICROSOFT_ENTRA"


def get_or_create(db, model, *, lookup, values):
    """Reuse an exact existing record or create it; reject conflicting data."""
    record = db.scalar(select(model).where(*lookup))

    if record is None:
        record = model(**values)
        db.add(record)
        db.flush()
        return record

    for field, expected in values.items():
        if getattr(record, field) != expected:
            raise RuntimeError(
                f"Existing {model.__name__} conflicts on field {field!r}. "
                "No changes were committed."
            )

    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        choices=("application", "test"),
        default="application",
        help="Target database. Test requires explicit Stage 9 mutation opt-in.",
    )
    args = parser.parse_args()
    settings = get_settings()

    if settings.environment != "development":
        raise RuntimeError("This bootstrap is restricted to development.")

    expected_issuer = (
        f"https://login.microsoftonline.com/{settings.entra_tenant_id}/v2.0"
    )

    print("Northstar local identity bootstrap")
    print("Enter the values from the validated Entra callback log.")
    print("Issuer and subject are hidden and will not be printed.")

    issuer = getpass("Validated Entra issuer: ").strip()
    subject = getpass("Validated Entra subject: ").strip()

    if issuer != expected_issuer:
        raise RuntimeError(
            "Issuer does not match the configured Entra tenant. Nothing was written."
        )

    if not subject or len(subject) > 255 or subject != subject.strip():
        raise RuntimeError("Invalid Entra subject. Nothing was written.")

    email = input("Your Entra account email (optional): ").strip() or None
    display_name = input("Your display name (optional): ").strip() or None

    if email and len(email) > 320:
        raise RuntimeError("Email exceeds the supported length.")

    if display_name and len(display_name) > 200:
        raise RuntimeError("Display name exceeds the supported length.")

    print()
    print("Provisioning plan:")
    print(f"  Organization: {ORG_NAME} ({ORG_CODE})")
    print(f"  Facility:     {FACILITY_NAME} ({FACILITY_CODE})")
    print(f"  Role:         {ROLE_NAME} ({ROLE_CODE})")
    print(f"  Permission:   {QUALITY_INSPECTIONS_READ.code}")
    print(f"  Customer role: {CUSTOMER_ROLE_NAME} ({CUSTOMER_ROLE_CODE})")
    print(f"  Permission:   {QUALITY_CUSTOMERS_READ.code}")
    print(f"  Permission:   {DOCUMENTS_RAG_RETRIEVE.code}")
    print(f"  Governance role: {GOVERNOR_ROLE_NAME} ({GOVERNOR_ROLE_CODE})")
    print(f"  Permission:   {DOCUMENTS_RAG_APPROVE.code}")
    print(f"  Permission:   {DOCUMENTS_RAG_REVOKE.code}")
    print("  Governance role is provisioned but not assigned to any user.")
    print("  Scope:        Miami facility only")
    print("  Entra link:   validated issuer and subject")
    print()
    confirmation = input("Type CREATE to proceed: ").strip()

    if confirmation != "CREATE":
        print("Cancelled. No database changes were made.")
        return

    db_engine = engine
    owns_engine = False
    if args.database == "test":
        if os.getenv("EF_ALLOW_STAGE9_TEST_DB_MUTATIONS") != "1":
            raise RuntimeError(
                "Test identity provisioning requires EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1."
            )
        password = settings.migration_password.get_secret_value()
        if not password:
            raise RuntimeError(
                "EF_MIGRATION_PASSWORD is required for the test database."
            )
        test_url = URL.create(
            "postgresql+psycopg",
            username=settings.migration_user,
            password=password,
            host=settings.database_host,
            port=settings.database_port,
            database=settings.database_testdb_name,
        )
        db_engine = create_engine(test_url, pool_pre_ping=True)
        owns_engine = True
        with db_engine.connect() as connection:
            database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            database_user = connection.execute(text("SELECT current_user")).scalar_one()
        if (
            database != settings.database_testdb_name
            or database == settings.database_name
            or database_user != settings.migration_user
        ):
            db_engine.dispose()
            raise RuntimeError("Refusing an unexpected test database or database user.")
    print(
        "Identity bootstrap target: "
        f"{settings.database_testdb_name if args.database == 'test' else settings.database_name}"
    )

    # Prevent SQLAlchemy development echo from printing bound identity values.
    db_engine.echo = False

    db = (
        SessionLocal()
        if args.database == "application"
        else Session(db_engine, autoflush=False, expire_on_commit=False)
    )

    try:
        with db.begin():
            organization = get_or_create(
                db,
                Organization,
                lookup=[Organization.code == ORG_CODE],
                values={
                    "code": ORG_CODE,
                    "name": ORG_NAME,
                    "status": "ACTIVE",
                },
            )

            facility = get_or_create(
                db,
                Facility,
                lookup=[
                    Facility.organization_id == organization.id,
                    Facility.code == FACILITY_CODE,
                ],
                values={
                    "organization_id": organization.id,
                    "code": FACILITY_CODE,
                    "name": FACILITY_NAME,
                    "status": "ACTIVE",
                },
            )

            permissions = [
                get_or_create(
                    db,
                    Permission,
                    lookup=[Permission.code == definition.code],
                    values={
                        "code": definition.code,
                        "name": definition.name,
                        "description": definition.description,
                        "status": "ACTIVE",
                    },
                )
                for definition in (
                    QUALITY_INSPECTIONS_READ,
                    DOCUMENTS_RAG_RETRIEVE,
                    DOCUMENTS_RAG_APPROVE,
                    DOCUMENTS_RAG_REVOKE,
                    QUALITY_CUSTOMERS_READ,
                )
            ]

            role = get_or_create(
                db,
                Role,
                lookup=[
                    Role.organization_id == organization.id,
                    Role.code == ROLE_CODE,
                ],
                values={
                    "organization_id": organization.id,
                    "code": ROLE_CODE,
                    "name": ROLE_NAME,
                    "description": (
                        "Read-only access to quality inspections "
                        "at the assigned facility."
                    ),
                    "status": "ACTIVE",
                },
            )

            customer_role = get_or_create(
                db,
                Role,
                lookup=[
                    Role.organization_id == organization.id,
                    Role.code == CUSTOMER_ROLE_CODE,
                ],
                values={
                    "organization_id": organization.id,
                    "code": CUSTOMER_ROLE_CODE,
                    "name": CUSTOMER_ROLE_NAME,
                    "description": (
                        "Read-only access to the organization customer catalogue; "
                        "does not grant inspection or sample access."
                    ),
                    "status": "ACTIVE",
                },
            )

            governor_role = get_or_create(
                db,
                Role,
                lookup=[
                    Role.organization_id == organization.id,
                    Role.code == GOVERNOR_ROLE_CODE,
                ],
                values={
                    "organization_id": organization.id,
                    "code": GOVERNOR_ROLE_CODE,
                    "name": GOVERNOR_ROLE_NAME,
                    "description": (
                        "May approve and revoke MQT quality-document "
                        "versions for RAG retrieval at an assigned facility."
                    ),
                    "status": "ACTIVE",
                },
            )

            permission_by_code = {
                permission.code: permission for permission in permissions
            }
            existing_viewer_governance_grant = db.scalar(
                select(RolePermission.role_id).where(
                    RolePermission.organization_id == organization.id,
                    RolePermission.role_id == role.id,
                    RolePermission.permission_id.in_(
                        (
                            permission_by_code[DOCUMENTS_RAG_APPROVE.code].id,
                            permission_by_code[DOCUMENTS_RAG_REVOKE.code].id,
                        )
                    ),
                )
            )
            if existing_viewer_governance_grant is not None:
                raise RuntimeError(
                    "QUALITY_VIEWER already has a governance permission. "
                    "Refusing to silently retain or alter that grant."
                )

            existing_governor_assignment = db.scalar(
                select(UserRoleAssignment.id).where(
                    UserRoleAssignment.organization_id == organization.id,
                    UserRoleAssignment.role_id == governor_role.id,
                    UserRoleAssignment.status == "ACTIVE",
                )
            )
            if existing_governor_assignment is not None:
                raise RuntimeError(
                    "QUALITY_DOCUMENT_GOVERNOR already has an active user "
                    "assignment. Refusing to modify or silently preserve it."
                )

            viewer_permissions = (
                permission_by_code[QUALITY_INSPECTIONS_READ.code],
                permission_by_code[DOCUMENTS_RAG_RETRIEVE.code],
            )
            customer_permissions = (permission_by_code[QUALITY_CUSTOMERS_READ.code],)
            governor_permissions = (
                permission_by_code[DOCUMENTS_RAG_APPROVE.code],
                permission_by_code[DOCUMENTS_RAG_REVOKE.code],
            )

            identity_link = db.scalar(
                select(UserIdentityLink).where(
                    UserIdentityLink.issuer == issuer,
                    UserIdentityLink.subject == subject,
                )
            )

            if identity_link is None:
                user = None

                if email:
                    existing_email_user = db.scalar(
                        select(User).where(User.email.ilike(email))
                    )
                    if existing_email_user is not None:
                        raise RuntimeError(
                            "That email is already linked to a local user. "
                            "Refusing to attach a new Entra identity by "
                            "email alone."
                        )

                user = User(
                    email=email,
                    display_name=display_name,
                    status="ACTIVE",
                )
                db.add(user)
                db.flush()

                identity_link = UserIdentityLink(
                    user_id=user.id,
                    provider=PROVIDER,
                    issuer=issuer,
                    subject=subject,
                    email=email,
                    email_verified=False,
                )
                db.add(identity_link)
                db.flush()
            else:
                user = db.get(User, identity_link.user_id)

                if user is None or user.status != "ACTIVE":
                    raise RuntimeError(
                        "The existing Entra identity is linked to an "
                        "inactive or missing user."
                    )

                if email and user.email and user.email.lower() != email.lower():
                    raise RuntimeError(
                        "The existing identity link has a different email. "
                        "No changes were committed."
                    )

            membership = db.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == user.id,
                    OrganizationMembership.organization_id == organization.id,
                )
            )

            if membership is None:
                membership = OrganizationMembership(
                    user_id=user.id,
                    organization_id=organization.id,
                    status="ACTIVE",
                )
                db.add(membership)
                db.flush()
            elif membership.status != "ACTIVE":
                raise RuntimeError(
                    "An inactive membership already exists. No changes were committed."
                )

            for target_role, role_permissions in (
                (role, viewer_permissions),
                (governor_role, governor_permissions),
                (customer_role, customer_permissions),
            ):
                for permission in role_permissions:
                    role_permission = db.get(
                        RolePermission,
                        (target_role.id, permission.id),
                    )

                    if role_permission is None:
                        db.add(
                            RolePermission(
                                organization_id=organization.id,
                                role_id=target_role.id,
                                permission_id=permission.id,
                            )
                        )

            assignment = db.scalar(
                select(UserRoleAssignment).where(
                    UserRoleAssignment.organization_id == organization.id,
                    UserRoleAssignment.membership_id == membership.id,
                    UserRoleAssignment.role_id == role.id,
                    UserRoleAssignment.facility_id == facility.id,
                    UserRoleAssignment.status == "ACTIVE",
                )
            )

            if assignment is None:
                organization_wide_assignment = db.scalar(
                    select(UserRoleAssignment).where(
                        UserRoleAssignment.organization_id == organization.id,
                        UserRoleAssignment.membership_id == membership.id,
                        UserRoleAssignment.role_id == role.id,
                        UserRoleAssignment.facility_id.is_(None),
                        UserRoleAssignment.status == "ACTIVE",
                    )
                )

                if organization_wide_assignment is not None:
                    raise RuntimeError(
                        "An organization-wide assignment already exists. "
                        "Refusing to broaden or duplicate access."
                    )

                db.add(
                    UserRoleAssignment(
                        organization_id=organization.id,
                        membership_id=membership.id,
                        role_id=role.id,
                        facility_id=facility.id,
                        status="ACTIVE",
                    )
                )

            customer_assignment = db.scalar(
                select(UserRoleAssignment).where(
                    UserRoleAssignment.organization_id == organization.id,
                    UserRoleAssignment.membership_id == membership.id,
                    UserRoleAssignment.role_id == customer_role.id,
                    UserRoleAssignment.facility_id.is_(None),
                    UserRoleAssignment.status == "ACTIVE",
                )
            )
            if customer_assignment is None:
                db.add(
                    UserRoleAssignment(
                        organization_id=organization.id,
                        membership_id=membership.id,
                        role_id=customer_role.id,
                        facility_id=None,
                        status="ACTIVE",
                    )
                )

        print()
        print("Bootstrap committed successfully.")
        print("Organization: NORTHSTAR")
        print("Facility:     MIAMI")
        print("Role:         QUALITY_VIEWER (MIAMI facility only)")
        print("Role:         QUALITY_CUSTOMER_VIEWER (organization scope)")
        print("Permission:   quality.customers.read")
        print("Permission:   quality.inspections.read")
        print("Permission:   documents.rag.retrieve")
        print("Governance role: QUALITY_DOCUMENT_GOVERNOR (not assigned)")
        print("Permission:   documents.rag.approve")
        print("Permission:   documents.rag.revoke")
        print("Scope:        MIAMI facility only")
        print("No sample or production data was created.")

    finally:
        db.close()
        if owns_engine:
            db_engine.dispose()


if __name__ == "__main__":
    main()
