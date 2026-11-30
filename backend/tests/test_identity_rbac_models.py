"""Tests for organization membership and RBAC ORM models."""

from sqlalchemy import ForeignKeyConstraint, Index, UniqueConstraint
from sqlalchemy.orm import configure_mappers

from enterprise_flow_ai_api.models import Base, identity


def test_rbac_tables_are_registered():
    expected_tables = {
        "identity.organization_memberships",
        "identity.roles",
        "identity.permissions",
        "identity.role_permissions",
        "identity.user_role_assignments",
    }

    assert expected_tables.issubset(Base.metadata.tables.keys())


def test_active_membership_is_unique_per_user_and_organization():
    table = Base.metadata.tables["identity.organization_memberships"]

    active_membership_index = next(
        index
        for index in table.indexes
        if index.name == "uq_organization_memberships_active_user_org"
    )

    assert isinstance(active_membership_index, Index)
    assert active_membership_index.unique is True
    assert tuple(column.name for column in active_membership_index.columns) == (
        "user_id",
        "organization_id",
    )
    assert str(active_membership_index.dialect_options["postgresql"]["where"]) == (
        "status = 'ACTIVE'"
    )

    assert not any(
        isinstance(constraint, UniqueConstraint)
        and {column.name for column in constraint.columns}
        == {"user_id", "organization_id"}
        for constraint in table.constraints
    )


def test_membership_has_composite_organization_key():
    table = Base.metadata.tables["identity.organization_memberships"]

    assert any(
        isinstance(constraint, UniqueConstraint)
        and {column.name for column in constraint.columns} == {"organization_id", "id"}
        for constraint in table.constraints
    )


def test_role_permission_uses_composite_primary_key():
    table = Base.metadata.tables["identity.role_permissions"]

    assert table.c.role_id.primary_key
    assert table.c.permission_id.primary_key
    assert len(table.primary_key.columns) == 2


def test_role_assignment_has_organization_scoped_foreign_keys():
    table = Base.metadata.tables["identity.user_role_assignments"]

    composite_targets = {
        tuple(element.target_fullname for element in constraint.elements)
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert (
        "identity.organization_memberships.organization_id",
        "identity.organization_memberships.id",
    ) in composite_targets

    assert (
        "platform.facilities.organization_id",
        "platform.facilities.id",
    ) in composite_targets


def test_role_assignment_supports_optional_facility_scope():
    table = Base.metadata.tables["identity.user_role_assignments"]

    assert table.c.organization_id.nullable is False
    assert table.c.membership_id.nullable is False
    assert table.c.facility_id.nullable is True


def test_role_assignment_has_active_scope_unique_indexes():
    table = Base.metadata.tables["identity.user_role_assignments"]

    index_names = {index.name for index in table.indexes}

    assert "uq_user_role_assignments_active_org_scope" in index_names
    assert "uq_user_role_assignments_active_facility_scope" in index_names


def test_rbac_relationships_resolve():
    configure_mappers()

    assert identity.User.memberships.property
    assert identity.OrganizationMembership.user.property
    assert identity.OrganizationMembership.organization.property
    assert identity.OrganizationMembership.role_assignments.property
    assert identity.Role.role_permissions.property
    assert identity.Permission.role_permissions.property
    assert identity.UserRoleAssignment.membership.property
    assert identity.UserRoleAssignment.role.property
    assert identity.Role.user_assignments.property


def test_identity_and_rbac_foreign_key_indexes_exist():
    expected_indexes = {
        "identity.role_permissions": {
            "ix_role_permissions_permission_id",
        },
        "identity.user_identity_links": {
            "ix_user_identity_links_user_id",
        },
        "identity.user_role_assignments": {
            "ix_user_role_assignments_org_facility",
            "ix_user_role_assignments_org_membership",
            "ix_user_role_assignments_org_role",
        },
    }

    for table_name, expected_names in expected_indexes.items():
        table = Base.metadata.tables[table_name]
        actual_names = {index.name for index in table.indexes}
        assert expected_names.issubset(actual_names)


def test_facility_foreign_key_indexes_are_partial():
    partial_indexes = {
        "identity.user_role_assignments": "ix_user_role_assignments_org_facility",
        "audit.audit_events": "ix_audit_events_org_facility",
    }

    for table_name, index_name in partial_indexes.items():
        table = Base.metadata.tables[table_name]
        index = next(item for item in table.indexes if item.name == index_name)
        where = index.dialect_options["postgresql"].get("where")

        assert where is not None
        assert "facility_id IS NOT NULL" in str(where)


def test_document_creator_references_specific_tenant_membership():
    table = Base.metadata.tables["documents.documents"]

    assert "created_by_membership_id" in table.c
    assert "created_by_user_id" not in table.c

    creator_fk = next(
        constraint
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
        and constraint.name == "fk_documents_creator_membership"
    )

    assert tuple(element.parent.name for element in creator_fk.elements) == (
        "organization_id",
        "created_by_membership_id",
    )

    assert tuple(element.target_fullname for element in creator_fk.elements) == (
        "identity.organization_memberships.organization_id",
        "identity.organization_memberships.id",
    )


def test_role_is_tenant_owned_and_code_is_unique_per_organization():
    table = Base.metadata.tables["identity.roles"]

    assert table.c.organization_id.nullable is False

    unique_constraints = {
        frozenset(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert frozenset({"organization_id", "id"}) in unique_constraints
    assert frozenset({"organization_id", "code"}) in unique_constraints

    organization_fk_targets = {
        element.target_fullname
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
        for element in constraint.elements
    }

    assert "platform.organizations.id" in organization_fk_targets
    assert not any(
        isinstance(constraint, UniqueConstraint)
        and {column.name for column in constraint.columns} == {"code"}
        for constraint in table.constraints
    )


def test_role_permission_has_tenant_scoped_role_foreign_key():
    table = Base.metadata.tables["identity.role_permissions"]

    composite_targets = {
        tuple(element.target_fullname for element in constraint.elements)
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert (
        "identity.roles.organization_id",
        "identity.roles.id",
    ) in composite_targets

    assert table.c.organization_id.nullable is False
    assert table.c.role_id.primary_key
    assert table.c.permission_id.primary_key


def test_role_assignment_has_tenant_scoped_role_foreign_key():
    table = Base.metadata.tables["identity.user_role_assignments"]

    composite_targets = {
        tuple(element.target_fullname for element in constraint.elements)
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert (
        "identity.roles.organization_id",
        "identity.roles.id",
    ) in composite_targets


def test_organization_and_role_relationships_resolve():
    from enterprise_flow_ai_api.models.platform.organization import Organization

    configure_mappers()

    assert Organization.roles.property
    assert identity.Role.organization.property


def test_role_assignment_relationships_only_synchronize_their_own_ids():
    configure_mappers()

    relationships = [
        (identity.Role, "user_assignments", "role_id"),
        (
            identity.OrganizationMembership,
            "role_assignments",
            "membership_id",
        ),
        (identity.UserRoleAssignment, "role", "role_id"),
        (identity.UserRoleAssignment, "membership", "membership_id"),
    ]

    for model, relationship_name, expected_column in relationships:
        relationship = getattr(model, relationship_name).property

        destinations = {
            (destination.table.fullname, destination.name)
            for _, destination in relationship.synchronize_pairs
        }

        assert destinations == {("identity.user_role_assignments", expected_column)}

        # Tenant identity remains part of the join, not a write destination.
        assert "organization_id" in str(relationship.primaryjoin)
