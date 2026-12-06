"""PostgreSQL integration tests for AutoUser provisioning."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.service_principal import (
    ServicePrincipal,
)
from enterprise_flow_ai_api.models.identity.user_role_assignment import (
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.identity.autouser_provisioning_service import (
    AUTOUSER_CODE,
    AUTOUSER_PERMISSIONS,
    AUTOUSER_ROLE_CODE,
    provision_autouser_for_organization,
)


def create_organization(session: Session) -> Organization:
    """Create a unique active organization for an integration test."""
    organization = Organization(
        code=f"IT-{uuid4().hex[:20]}",
        name="AutoUser PostgreSQL Integration Test",
        status="ACTIVE",
    )
    session.add(organization)
    session.flush()
    return organization


def row_count(session: Session, model: type) -> int:
    """Return the number of rows for a mapped model."""
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_postgres_provisioning_is_idempotent(db_session: Session) -> None:
    organization = create_organization(db_session)

    first = provision_autouser_for_organization(
        db_session,
        organization_id=organization.id,
    )
    second = provision_autouser_for_organization(
        db_session,
        organization_id=organization.id,
    )

    assert first == second

    service_principal = db_session.get(
        ServicePrincipal,
        first.service_principal_id,
    )
    assert service_principal is not None
    assert service_principal.code == AUTOUSER_CODE
    assert service_principal.status == "ACTIVE"

    memberships = db_session.scalars(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization.id,
            OrganizationMembership.service_principal_id == first.service_principal_id,
        )
    ).all()
    assert len(memberships) == 1

    roles = db_session.scalars(
        select(Role).where(
            Role.organization_id == organization.id,
            Role.code == AUTOUSER_ROLE_CODE,
        )
    ).all()
    assert len(roles) == 1

    assignments = db_session.scalars(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == organization.id,
            UserRoleAssignment.membership_id == first.membership_id,
            UserRoleAssignment.status == "ACTIVE",
        )
    ).all()
    assert len(assignments) == 1
    assert assignments[0].role_id == first.role_id
    assert assignments[0].facility_id is None

    permission_codes = set(
        db_session.scalars(
            select(Permission.code)
            .join(
                RolePermission,
                RolePermission.permission_id == Permission.id,
            )
            .where(
                RolePermission.organization_id == organization.id,
                RolePermission.role_id == first.role_id,
            )
        ).all()
    )

    expected_codes = {definition.code for definition in AUTOUSER_PERMISSIONS}
    assert permission_codes == expected_codes
    assert "quality.dispositions.approve" not in permission_codes


def test_postgres_provisioning_is_organization_scoped(
    db_session: Session,
) -> None:
    first_organization = create_organization(db_session)
    second_organization = create_organization(db_session)

    first = provision_autouser_for_organization(
        db_session,
        organization_id=first_organization.id,
    )
    second = provision_autouser_for_organization(
        db_session,
        organization_id=second_organization.id,
    )

    assert first.service_principal_id == second.service_principal_id
    assert first.organization_id != second.organization_id
    assert first.membership_id != second.membership_id
    assert first.role_id != second.role_id
    assert first.role_assignment_id != second.role_assignment_id

    organization_ids = [
        first_organization.id,
        second_organization.id,
    ]
    
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(OrganizationMembership)
            .where(
                OrganizationMembership.organization_id.in_(organization_ids)
            )
        )
        == 2
    )
    
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Role)
            .where(Role.organization_id.in_(organization_ids))
        )
        == 2
    )
    
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(UserRoleAssignment)
            .where(
                UserRoleAssignment.organization_id.in_(organization_ids)
            )
        )
        == 2
    )

    first_role_permissions = db_session.scalars(
        select(RolePermission).where(
            RolePermission.organization_id == first_organization.id,
            RolePermission.role_id == first.role_id,
        )
    ).all()

    second_role_permissions = db_session.scalars(
        select(RolePermission).where(
            RolePermission.organization_id == second_organization.id,
            RolePermission.role_id == second.role_id,
        )
    ).all()

    assert len(first_role_permissions) == 2
    assert len(second_role_permissions) == 2


def test_postgres_provisioning_rolls_back_with_caller_transaction(
    db_session: Session,
) -> None:
    organization = create_organization(db_session)

    with db_session.begin_nested() as savepoint:
        result = provision_autouser_for_organization(
            db_session,
            organization_id=organization.id,
        )
        savepoint.rollback()

    membership = db_session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization.id,
        )
    )
    role = db_session.scalar(
        select(Role).where(
            Role.organization_id == organization.id,
            Role.code == AUTOUSER_ROLE_CODE,
        )
    )
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == organization.id,
        )
    )

    assert membership is None
    assert role is None
    assert assignment is None

    # The organization was created outside the savepoint and remains.
    assert db_session.get(Organization, organization.id) is not None

    # The result identifiers were generated, but the provisioning rows
    # were rolled back by the caller-owned savepoint.
    assert result.organization_id == organization.id


def test_postgres_concurrent_provisioning_does_not_duplicate_rows(
    postgres_engine: Engine,
) -> None:
    organization_id = uuid4()

    with Session(postgres_engine) as setup_session:
        organization = Organization(
            id=organization_id,
            code=f"IT-{uuid4().hex[:20]}",
            name="AutoUser Concurrent Integration Test",
            status="ACTIVE",
        )
        setup_session.add(organization)
        setup_session.commit()

    def provision() -> object:
        with Session(postgres_engine) as session, session.begin():
            return provision_autouser_for_organization(
                session,
                organization_id=organization_id,
            )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first_future = executor.submit(provision)
            second_future = executor.submit(provision)

            first = first_future.result(timeout=30)
            second = second_future.result(timeout=30)

        assert first == second

        with Session(postgres_engine) as verification_session:
            memberships = verification_session.scalars(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == organization_id,
                )
            ).all()

            roles = verification_session.scalars(
                select(Role).where(
                    Role.organization_id == organization_id,
                    Role.code == AUTOUSER_ROLE_CODE,
                )
            ).all()

            assignments = verification_session.scalars(
                select(UserRoleAssignment).where(
                    UserRoleAssignment.organization_id == organization_id,
                    UserRoleAssignment.status == "ACTIVE",
                )
            ).all()

            assert len(memberships) == 1
            assert len(roles) == 1
            assert len(assignments) == 1
            assert assignments[0].facility_id is None
    finally:
        with (
            Session(postgres_engine) as cleanup_session,
            cleanup_session.begin(),
        ):
            membership_ids = select(OrganizationMembership.id).where(
                OrganizationMembership.organization_id == organization_id,
            )

            role_ids = select(Role.id).where(
                Role.organization_id == organization_id,
            )

            cleanup_session.execute(
                delete(UserRoleAssignment).where(
                    UserRoleAssignment.organization_id == organization_id,
                )
            )
            cleanup_session.execute(
                delete(RolePermission).where(
                    RolePermission.organization_id == organization_id,
                )
            )
            cleanup_session.execute(
                delete(OrganizationMembership).where(
                    OrganizationMembership.id.in_(membership_ids),
                )
            )
            cleanup_session.execute(delete(Role).where(Role.id.in_(role_ids)))
            cleanup_session.execute(
                delete(Organization).where(
                    Organization.id == organization_id,
                )
            )
