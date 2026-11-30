"""Tests for the ApprovalAssignment ORM model."""

from enterprise_flow_ai_api.models.workflow import ApprovalAssignment


def test_approval_assignment_table_definition():
    table = ApprovalAssignment.__table__

    assert table.name == "approval_assignments"
    assert table.schema == "workflow"

    expected_columns = {
        "id",
        "organization_id",
        "approval_request_id",
        "assigned_to_membership_id",
        "assigned_by_membership_id",
        "status",
        "assignment_order",
        "assigned_at",
        "completed_at",
        "created_at",
        "updated_at",
    }

    assert set(table.columns.keys()) == expected_columns


def test_approval_assignment_required_and_optional_columns():
    table = ApprovalAssignment.__table__

    required_columns = {
        "id",
        "organization_id",
        "approval_request_id",
        "assigned_to_membership_id",
        "status",
        "assignment_order",
        "assigned_at",
        "created_at",
        "updated_at",
    }

    optional_columns = {
        "assigned_by_membership_id",
        "completed_at",
    }

    for column_name in required_columns:
        assert table.columns[column_name].nullable is False

    for column_name in optional_columns:
        assert table.columns[column_name].nullable is True


def test_approval_assignment_status_default():
    column = ApprovalAssignment.__table__.columns["status"]

    assert column.default.arg == "PENDING"
    assert str(column.server_default.arg) == "'PENDING'"


def test_approval_assignment_tenant_scoped_unique_constraint():
    table = ApprovalAssignment.__table__

    unique_constraints = {
        frozenset(column.name for column in constraint.columns)
        for constraint in table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
    }

    assert frozenset({"organization_id", "id"}) in unique_constraints


def test_approval_assignment_composite_foreign_keys():
    table = ApprovalAssignment.__table__

    expected_foreign_keys = {
        "fk_approval_assignments_org_request": (
            ["organization_id", "approval_request_id"],
            [
                "workflow.approval_requests.organization_id",
                "workflow.approval_requests.id",
            ],
        ),
        "fk_approval_assignments_assignee_membership": (
            ["organization_id", "assigned_to_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
        ),
        "fk_approval_assignments_assigner_membership": (
            ["organization_id", "assigned_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
        ),
    }

    actual_foreign_keys = {
        constraint.name: constraint for constraint in table.foreign_key_constraints
    }

    for name, (source_columns, target_columns) in expected_foreign_keys.items():
        constraint = actual_foreign_keys[name]

        assert [column.name for column in constraint.columns] == source_columns
        assert [
            element.target_fullname for element in constraint.elements
        ] == target_columns
        assert constraint.ondelete == "RESTRICT"


def test_approval_assignment_check_constraints():
    table = ApprovalAssignment.__table__

    check_constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if constraint.__class__.__name__ == "CheckConstraint"
    }

    status_constraint = "ck_approval_assignments_status"
    assert status_constraint in check_constraints

    for status in ("PENDING", "COMPLETED", "REASSIGNED", "CANCELLED"):
        assert status in check_constraints[status_constraint]

    assignee_constraint = "ck_approval_assignments_assignee_differs_from_assigner"
    assert assignee_constraint in check_constraints
    assert "assigned_to_membership_id" in check_constraints[assignee_constraint]
    assert "assigned_by_membership_id" in check_constraints[assignee_constraint]


def test_approval_assignment_indexes():
    table = ApprovalAssignment.__table__

    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in table.indexes
    }

    assert indexes["ix_approval_assignments_org_request_status"] == (
        "organization_id",
        "approval_request_id",
        "status",
    )

    assert indexes["ix_approval_assignments_org_assignee_status"] == (
        "organization_id",
        "assigned_to_membership_id",
        "status",
    )
