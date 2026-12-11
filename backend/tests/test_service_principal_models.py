from sqlalchemy import CheckConstraint

from enterprise_flow_ai_api.models.identity import (
    OrganizationMembership,
    ServicePrincipal,
)


def test_service_principal_is_registered_in_identity_schema():
    table = ServicePrincipal.__table__

    assert table.schema == "identity"
    assert table.name == "service_principals"
    assert table.c.code.unique is True
    assert table.c.status.nullable is False


def test_membership_supports_human_or_service_identity():
    table = OrganizationMembership.__table__

    assert table.c.user_id.nullable is True
    assert table.c.service_principal_id.nullable is True

    constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    expression = constraints[
        "ck_organization_memberships_membership_identity_exactly_one"
    ]

    assert "user_id IS NOT NULL" in expression
    assert "service_principal_id IS NOT NULL" in expression
    assert "user_id IS NULL" in expression
    assert "service_principal_id IS NULL" in expression


def test_human_and_service_memberships_have_separate_active_uniqueness():
    indexes = {index.name: index for index in OrganizationMembership.__table__.indexes}

    assert indexes["uq_organization_memberships_active_user_org"].unique is True

    assert (
        indexes["uq_organization_memberships_active_service_principal_org"].unique
        is True
    )
