"""Tests for the ApprovalRequest ORM model."""

from enterprise_flow_ai_api.models.workflow import ApprovalRequest


def test_approval_request_table_definition():
    table = ApprovalRequest.__table__

    assert table.name == "approval_requests"
    assert table.schema == "workflow"

    expected_columns = {
        "id",
        "organization_id",
        "workflow_task_id",
        "approval_policy_version_id",
        "business_object_reference_id",
        "request_code",
        "requested_by_membership_id",
        "status",
        "request_reason",
        "request_snapshot",
        "correlation_id",
        "submitted_at",
        "expires_at",
        "completed_at",
        "created_at",
        "updated_at",
    }

    assert set(table.columns.keys()) == expected_columns


def test_approval_request_required_and_optional_columns():
    table = ApprovalRequest.__table__

    required_columns = {
        "id",
        "organization_id",
        "approval_policy_version_id",
        "request_code",
        "requested_by_membership_id",
        "status",
        "request_reason",
        "request_snapshot",
        "submitted_at",
        "created_at",
        "updated_at",
    }

    optional_columns = {
        "workflow_task_id",
        "business_object_reference_id",
        "correlation_id",
        "expires_at",
        "completed_at",
    }

    for column_name in required_columns:
        assert table.columns[column_name].nullable is False

    for column_name in optional_columns:
        assert table.columns[column_name].nullable is True


def test_approval_request_status_default():
    column = ApprovalRequest.__table__.columns["status"]

    assert column.default.arg == "PENDING"
    assert str(column.server_default.arg) == "'PENDING'"


def test_approval_request_tenant_scoped_unique_constraints():
    table = ApprovalRequest.__table__

    unique_constraints = {
        frozenset(column.name for column in constraint.columns)
        for constraint in table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
    }

    assert frozenset({"organization_id", "id"}) in unique_constraints
    assert frozenset({"organization_id", "request_code"}) in unique_constraints


def test_approval_request_composite_foreign_keys():
    table = ApprovalRequest.__table__

    expected_foreign_keys = {
        "fk_approval_requests_org_workflow_task": (
            ["organization_id", "workflow_task_id"],
            [
                "workflow.workflow_tasks.organization_id",
                "workflow.workflow_tasks.id",
            ],
        ),
        "fk_approval_requests_org_policy_version": (
            ["organization_id", "approval_policy_version_id"],
            [
                "workflow.approval_policy_versions.organization_id",
                "workflow.approval_policy_versions.id",
            ],
        ),
        "fk_approval_requests_org_business_object": (
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
        ),
        "fk_approval_requests_requester_membership": (
            ["organization_id", "requested_by_membership_id"],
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


def test_approval_request_check_constraints():
    table = ApprovalRequest.__table__

    check_constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if constraint.__class__.__name__ == "CheckConstraint"
    }

    assert "ck_approval_requests_status" in check_constraints
    assert "PENDING" in check_constraints["ck_approval_requests_status"]
    assert "APPROVED" in check_constraints["ck_approval_requests_status"]
    assert "REJECTED" in check_constraints["ck_approval_requests_status"]
    assert "CANCELLED" in check_constraints["ck_approval_requests_status"]
    assert "EXPIRED" in check_constraints["ck_approval_requests_status"]

    expiry_constraint = "ck_approval_requests_expiry_after_submission"
    assert expiry_constraint in check_constraints
    assert "expires_at" in check_constraints[expiry_constraint]
    assert "submitted_at" in check_constraints[expiry_constraint]


def test_approval_request_indexes():
    table = ApprovalRequest.__table__

    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in table.indexes
    }

    assert indexes["ix_approval_requests_org_status_submitted"] == (
        "organization_id",
        "status",
        "submitted_at",
    )

    assert indexes["ix_approval_requests_org_business_object"] == (
        "organization_id",
        "business_object_reference_id",
    )

    assert indexes["ix_approval_requests_org_policy_version"] == (
        "organization_id",
        "approval_policy_version_id",
    )
