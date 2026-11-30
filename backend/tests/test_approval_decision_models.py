"""Tests for the ApprovalDecision ORM model."""

from enterprise_flow_ai_api.models.workflow import ApprovalDecision


def test_approval_decision_table_definition():
    table = ApprovalDecision.__table__

    assert table.name == "approval_decisions"
    assert table.schema == "workflow"

    expected_columns = {
        "id",
        "organization_id",
        "approval_assignment_id",
        "decided_by_membership_id",
        "decision",
        "comments",
        "decided_at",
        "created_at",
    }

    assert set(table.columns.keys()) == expected_columns


def test_approval_decision_required_and_optional_columns():
    table = ApprovalDecision.__table__

    required_columns = {
        "id",
        "organization_id",
        "approval_assignment_id",
        "decided_by_membership_id",
        "decision",
        "decided_at",
        "created_at",
    }

    optional_columns = {"comments"}

    for column_name in required_columns:
        assert table.columns[column_name].nullable is False

    for column_name in optional_columns:
        assert table.columns[column_name].nullable is True


def test_approval_decision_unique_assignment_constraint():
    table = ApprovalDecision.__table__

    unique_constraints = {
        frozenset(column.name for column in constraint.columns)
        for constraint in table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
    }

    assert (
        frozenset({"organization_id", "approval_assignment_id"}) in unique_constraints
    )


def test_approval_decision_composite_foreign_keys():
    table = ApprovalDecision.__table__

    expected_foreign_keys = {
        "fk_approval_decisions_org_assignment": (
            ["organization_id", "approval_assignment_id"],
            [
                "workflow.approval_assignments.organization_id",
                "workflow.approval_assignments.id",
            ],
        ),
        "fk_approval_decisions_decider_membership": (
            ["organization_id", "decided_by_membership_id"],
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


def test_approval_decision_check_constraints():
    table = ApprovalDecision.__table__

    check_constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if constraint.__class__.__name__ == "CheckConstraint"
    }

    decision_constraint = "ck_approval_decisions_decision"

    assert decision_constraint in check_constraints
    assert "APPROVED" in check_constraints[decision_constraint]
    assert "REJECTED" in check_constraints[decision_constraint]


def test_approval_decision_indexes():
    table = ApprovalDecision.__table__

    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in table.indexes
    }

    assert indexes["ix_approval_decisions_org_decider_decided_at"] == (
        "organization_id",
        "decided_by_membership_id",
        "decided_at",
    )
