"""Link a dedicated human Entra identity to NORTHSTAR in the isolated test DB.

This path creates only a user, Entra identity link, and active organization
membership. It never creates or assigns roles, permissions, or facilities.

Dry-run (default):
    uv run python scripts/link_stage9_test_governor_identity.py

Apply:
    EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
      uv run python scripts/link_stage9_test_governor_identity.py --apply
"""
from __future__ import annotations

import argparse
import os
from getpass import getpass

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.models.identity import (
    OrganizationMembership,
    User,
    UserIdentityLink,
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform import Organization

ORG_CODE = "NORTHSTAR"
PROVIDER = "MICROSOFT_ENTRA"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Commit the identity link and membership. "
            "Default is rollback-only dry-run."
        ),
    )
    args = parser.parse_args()
    settings = get_settings()

    if settings.environment != "development":
        raise RuntimeError(
            "This test identity-linking path is restricted to development."
        )

    expected_issuer = settings.entra_authority
    if not expected_issuer:
        raise RuntimeError("Microsoft Entra tenant configuration is required.")

    print("Stage 9 test governor identity link")
    print("Use values from the validated Entra callback. Do not provide an ID token.")
    issuer = getpass("Validated Entra issuer: ").strip()
    subject = getpass("Validated Entra subject: ").strip()
    email = input("Governor Entra account email (optional): ").strip() or None
    display_name = input("Governor display name (optional): ").strip() or None

    if issuer != expected_issuer:
        raise RuntimeError("Issuer does not match the configured Entra tenant.")
    if not subject or len(subject) > 255 or subject != subject.strip():
        raise RuntimeError("Invalid Entra subject.")
    if email and len(email) > 320:
        raise RuntimeError("Email exceeds the supported length.")
    if display_name and len(display_name) > 200:
        raise RuntimeError("Display name exceeds the supported length.")

    if args.apply and os.getenv("EF_ALLOW_STAGE9_TEST_DB_MUTATIONS") != "1":
        raise RuntimeError(
            "Apply requires EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1."
        )

    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required for the test database.")

    url = URL.create(
        "postgresql+psycopg",
        username=settings.migration_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )
    db_engine = create_engine(url, pool_pre_ping=True)
    try:
        with db_engine.connect() as connection:
            database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            database_user = connection.execute(
                text("SELECT current_user")
            ).scalar_one()
            read_only = connection.execute(
                text("SHOW transaction_read_only")
            ).scalar_one()
        if (
            database != settings.database_testdb_name
            or database == settings.database_name
            or database_user != settings.migration_user
            or read_only != "off"
        ):
            raise RuntimeError(
                "Refusing an unexpected database, user, or transaction mode."
            )

        with Session(db_engine, autoflush=False, expire_on_commit=False) as db:
            organization = db.scalar(
                select(Organization).where(Organization.code == ORG_CODE)
            )
            if organization is None or organization.status != "ACTIVE":
                raise RuntimeError("Active NORTHSTAR organization not found.")

            identity_link = db.scalar(
                select(UserIdentityLink).where(
                    UserIdentityLink.issuer == issuer,
                    UserIdentityLink.subject == subject,
                )
            )
            if identity_link is None:
                if email and db.scalar(
                    select(User.id).where(User.email.ilike(email))
                ) is not None:
                    raise RuntimeError(
                        "That email already belongs to a local user. "
                        "Refusing to link by email alone."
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
                link_action = "create new human user and Entra identity link"
            else:
                if identity_link.provider != PROVIDER:
                    raise RuntimeError("Existing identity link has an unexpected provider.")
                user = db.get(User, identity_link.user_id)
                if user is None or user.status != "ACTIVE":
                    raise RuntimeError(
                        "Existing Entra identity is not linked to an active user."
                    )
                if email and user.email and user.email.casefold() != email.casefold():
                    raise RuntimeError("Existing identity link has a different email.")
                link_action = "reuse existing Entra identity link without changing the user"

            membership = db.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == organization.id,
                    OrganizationMembership.user_id == user.id,
                )
            )
            if membership is not None and membership.status != "ACTIVE":
                raise RuntimeError(
                    "An inactive NORTHSTAR membership exists. Refusing to reactivate it."
                )

            if membership is None:
                membership = OrganizationMembership(
                    user_id=user.id,
                    organization_id=organization.id,
                    status="ACTIVE",
                )
                db.add(membership)
                db.flush()
                membership_action = "create active NORTHSTAR membership"
            else:
                membership_action = "reuse existing active NORTHSTAR membership"

            active_assignment = db.scalar(
                select(UserRoleAssignment.id).where(
                    UserRoleAssignment.organization_id == organization.id,
                    UserRoleAssignment.membership_id == membership.id,
                    UserRoleAssignment.status == "ACTIVE",
                )
            )
            if active_assignment is not None:
                raise RuntimeError(
                    "This identity already has an active NORTHSTAR role assignment. "
                    "Refusing to reuse a viewer or other privileged identity."
                )

            print()
            print("Validated target:")
            print(f"  Database:      {settings.database_testdb_name}")
            print(f"  Organization:  {ORG_CODE}")
            print(f"  Identity:      {link_action}")
            print(f"  Membership:    {membership_action}")
            print(f"  Membership ID: {membership.id}")
            print("  Role changes:  NONE")
            print("  Permissions:   NONE")
            print("  Facility:      NONE")
            if args.apply:
                confirmation = input(
                    "Type LINK to commit these identity-only changes: "
                ).strip()
                if confirmation != "LINK":
                    db.rollback()
                    print("Cancelled. No database changes were committed.")
                    return 0
                db.commit()
                print("Committed identity link and active NORTHSTAR membership.")
            else:
                db.rollback()
                print("DRY RUN — transaction rolled back; no database changes committed.")
        return 0
    finally:
        db_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
