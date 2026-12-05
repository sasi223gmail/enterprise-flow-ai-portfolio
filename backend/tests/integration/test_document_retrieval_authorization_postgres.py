"""PostgreSQL integration tests for real RAG retrieval authorization."""

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.permission_catalog import DOCUMENTS_RAG_RETRIEVE
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.service_principal import ServicePrincipal
from enterprise_flow_ai_api.models.identity.user import User
from enterprise_flow_ai_api.models.identity.user_role_assignment import (
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.documents.document_retrieval_governance_service import (
    DocumentRetrievalGovernanceAuthorizationError,
    _require_authorized_human,
)


def create_authorization_graph(
    db_session: Session,
    *,
    assignment_facility_id=None,
) -> tuple[OrganizationMembership, Facility, Facility]:
    """Create an isolated organization, human membership, and retrieval grant."""
    organization = Organization(
        code=f"RAG-AUTH-{uuid4().hex[:16]}",
        name="RAG Authorization Integration Test",
        status="ACTIVE",
    )
    db_session.add(organization)
    db_session.flush()

    assigned_facility = Facility(
        organization_id=organization.id,
        code="RAG-A",
        name="RAG Authorization Facility A",
        status="ACTIVE",
    )
    other_facility = Facility(
        organization_id=organization.id,
        code="RAG-B",
        name="RAG Authorization Facility B",
        status="ACTIVE",
    )
    user = User(
        email=f"{uuid4().hex}@example.invalid",
        display_name="RAG Authorization Tester",
        status="ACTIVE",
    )
    db_session.add_all([assigned_facility, other_facility, user])
    db_session.flush()

    membership = OrganizationMembership(
        organization_id=organization.id,
        user_id=user.id,
        service_principal_id=None,
        status="ACTIVE",
    )
    role = Role(
        organization_id=organization.id,
        code=f"RAG_READER_{uuid4().hex[:12]}",
        name="RAG Reader",
        status="ACTIVE",
    )
    permission = db_session.scalar(
        select(Permission).where(
            Permission.code == DOCUMENTS_RAG_RETRIEVE.code
        )
    )
    if permission is None:
        permission = Permission(
            code=DOCUMENTS_RAG_RETRIEVE.code,
            name=DOCUMENTS_RAG_RETRIEVE.name,
            description=DOCUMENTS_RAG_RETRIEVE.description,
            status="ACTIVE",
        )
        db_session.add(permission)
    elif permission.status != "ACTIVE":
        permission.status = "ACTIVE"

    db_session.add_all([membership, role])
    db_session.flush()

    db_session.add_all(
        [
            RolePermission(
                organization_id=organization.id,
                role_id=role.id,
                permission_id=permission.id,
            ),
            UserRoleAssignment(
                organization_id=organization.id,
                membership_id=membership.id,
                role_id=role.id,
                facility_id=assignment_facility_id,
                status="ACTIVE",
            ),
        ]
    )
    db_session.flush()

    return membership, assigned_facility, other_facility


def test_postgres_retrieval_authorization_allows_matching_facility(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )
    # The fixture's assignment is organization-wide by default; replace it
    # with an exact facility grant to exercise facility matching.
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = assigned_facility.id
    db_session.flush()

    result = _require_authorized_human(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        permission_code=DOCUMENTS_RAG_RETRIEVE.code,
        facility_id=assigned_facility.id,
    )

    assert result.id == membership.id


def test_postgres_retrieval_authorization_rejects_other_facility(
    db_session: Session,
) -> None:
    membership, assigned_facility, other_facility = create_authorization_graph(
        db_session,
    )
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = assigned_facility.id
    db_session.flush()

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=membership.organization_id,
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=other_facility.id,
        )


def test_postgres_retrieval_authorization_allows_org_wide_grant(
    db_session: Session,
) -> None:
    membership, _assigned_facility, other_facility = create_authorization_graph(
        db_session,
    )

    result = _require_authorized_human(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        permission_code=DOCUMENTS_RAG_RETRIEVE.code,
        facility_id=other_facility.id,
    )

    assert result.id == membership.id


def test_postgres_retrieval_authorization_rejects_wrong_organization(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=uuid4(),
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=assigned_facility.id,
        )


def test_postgres_retrieval_authorization_rejects_unknown_permission(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )

    with pytest.raises(ValueError, match="not registered"):
        _require_authorized_human(
            db_session,
            organization_id=membership.organization_id,
            membership_id=membership.id,
            permission_code="documents.rag.unknown",
            facility_id=assigned_facility.id,
        )


def test_postgres_retrieval_authorization_rejects_inactive_membership(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )
    membership.status = "INACTIVE"
    db_session.flush()

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=membership.organization_id,
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=assigned_facility.id,
        )


def test_postgres_retrieval_authorization_rejects_service_principal(
    db_session: Session,
) -> None:
    organization = Organization(
        code=f"RAG-SP-{uuid4().hex[:16]}",
        name="RAG Service Principal Authorization Test",
        status="ACTIVE",
    )
    db_session.add(organization)
    db_session.flush()

    facility = Facility(
        organization_id=organization.id,
        code="RAG-SP",
        name="RAG Service Principal Facility",
        status="ACTIVE",
    )
    service_principal = ServicePrincipal(
        code=f"RAG-SP-{uuid4().hex[:12]}",
        name="RAG Service Principal",
        status="ACTIVE",
    )
    db_session.add_all([facility, service_principal])
    db_session.flush()

    membership = OrganizationMembership(
        organization_id=organization.id,
        user_id=None,
        service_principal_id=service_principal.id,
        status="ACTIVE",
    )
    db_session.add(membership)
    db_session.flush()

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=organization.id,
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=facility.id,
        )
