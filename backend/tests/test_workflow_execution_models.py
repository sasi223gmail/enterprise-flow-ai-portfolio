"""Tests for workflow execution ORM models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

from enterprise_flow_ai_api.models.workflow import (
    WorkflowDefinitionVersion,
    WorkflowInstance,
    WorkflowTask,
)


def _unique_column_sets(model):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def _check_names(model):
    return {
        constraint.name
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    }


def test_workflow_version_has_definition_scoped_candidate_key():
    assert (
        "organization_id",
        "workflow_definition_id",
        "id",
    ) in _unique_column_sets(WorkflowDefinitionVersion)


def test_workflow_instance_metadata_and_schema():
    table = WorkflowInstance.__table__

    assert table.schema == "workflow"
    assert table.name == "workflow_instances"

    assert {
        "organization_id",
        "workflow_definition_id",
        "workflow_definition_version_id",
        "status",
        "current_stage_code",
        "correlation_id",
        "idempotency_key",
        "initiated_by_membership_id",
        "started_at",
        "completed_at",
    }.issubset(table.columns.keys())

    assert (
        "organization_id",
        "idempotency_key",
    ) in _unique_column_sets(WorkflowInstance)


def test_workflow_instance_pins_version_to_same_definition_and_tenant():
    constraints = [
        constraint
        for constraint in WorkflowInstance.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    version_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_workflow_instances_org_definition_version"
    )

    assert [element.parent.name for element in version_fk.elements] == [
        "organization_id",
        "workflow_definition_id",
        "workflow_definition_version_id",
    ]

    assert [element.target_fullname for element in version_fk.elements] == [
        "workflow.workflow_definition_versions.organization_id",
        "workflow.workflow_definition_versions.workflow_definition_id",
        "workflow.workflow_definition_versions.id",
    ]


def test_workflow_instance_has_initiator_tenant_constraint():
    constraints = [
        constraint
        for constraint in WorkflowInstance.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    assert any(
        constraint.name == "fk_workflow_instances_initiator_membership"
        and len(constraint.elements) == 2
        for constraint in constraints
    )


def test_workflow_task_metadata_and_schema():
    table = WorkflowTask.__table__

    assert table.schema == "workflow"
    assert table.name == "workflow_tasks"

    assert {
        "organization_id",
        "workflow_instance_id",
        "stage_code",
        "task_code",
        "task_type",
        "status",
        "assigned_to_membership_id",
        "assigned_role_id",
        "due_at",
        "started_at",
        "completed_at",
    }.issubset(table.columns.keys())


def test_workflow_task_has_tenant_aware_assignment_foreign_keys():
    constraints = {
        constraint.name: constraint
        for constraint in WorkflowTask.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    expected = {
        "fk_workflow_tasks_org_instance",
        "fk_workflow_tasks_assigned_membership",
        "fk_workflow_tasks_assigned_role",
    }

    assert expected.issubset(constraints.keys())

    for name in expected:
        assert len(constraints[name].elements) == 2


def test_workflow_task_has_assignment_exclusivity_and_lifecycle_checks():
    names = _check_names(WorkflowTask)

    assert any(name.endswith("_task_type") for name in names)
    assert any(name.endswith("_status") for name in names)
    assert any(name.endswith("_assignment_exclusive") for name in names)


def test_workflow_task_assignments_are_optional():
    table = WorkflowTask.__table__

    assert table.c.assigned_to_membership_id.nullable is True
    assert table.c.assigned_role_id.nullable is True
