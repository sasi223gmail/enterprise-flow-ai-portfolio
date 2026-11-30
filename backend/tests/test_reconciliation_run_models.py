"""Tests for reconciliation run model."""

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint

from enterprise_flow_ai_api.models.workflow.reconciliation_run import (
    ReconciliationRun,
)


def _unique_column_sets(model):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def test_reconciliation_run_has_expected_columns():
    table = ReconciliationRun.__table__

    assert table.schema == "workflow"
    assert table.name == "reconciliation_runs"

    assert set(table.columns.keys()) == {
        "id",
        "organization_id",
        "workflow_task_id",
        "facility_id",
        "reconciliation_code",
        "rule_version",
        "status",
        "trigger_type",
        "triggered_by_membership_id",
        "rerun_of_id",
        "idempotency_key",
        "source_watermarks",
        "rule_snapshot",
        "correlation_id",
        "started_at",
        "completed_at",
        "created_at",
        "updated_at",
    }


def test_reconciliation_run_has_expected_defaults_and_nullability():
    table = ReconciliationRun.__table__

    assert table.c.status.default.arg == "QUEUED"
    assert table.c.status.server_default.arg.text == "'QUEUED'"

    assert table.c.facility_id.nullable is True
    assert table.c.triggered_by_membership_id.nullable is True
    assert table.c.rerun_of_id.nullable is True
    assert table.c.source_watermarks.nullable is True

    assert table.c.rule_snapshot.nullable is False
    assert table.c.idempotency_key.nullable is False


def test_reconciliation_run_has_tenant_scoped_unique_constraints():
    unique_sets = _unique_column_sets(ReconciliationRun)

    assert ("organization_id", "id") in unique_sets
    assert (
        "organization_id",
        "workflow_task_id",
        "id",
    ) in unique_sets
    assert (
        "organization_id",
        "workflow_task_id",
        "idempotency_key",
    ) in unique_sets


def test_reconciliation_run_has_tenant_aware_foreign_keys():
    constraints = [
        constraint
        for constraint in ReconciliationRun.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    task_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_reconciliation_runs_org_task"
    )

    facility_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_reconciliation_runs_org_facility"
    )

    membership_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_reconciliation_runs_triggered_by_membership"
    )

    assert [element.parent.name for element in task_fk.elements] == [
        "organization_id",
        "workflow_task_id",
    ]
    assert [element.target_fullname for element in task_fk.elements] == [
        "workflow.workflow_tasks.organization_id",
        "workflow.workflow_tasks.id",
    ]

    assert [element.parent.name for element in facility_fk.elements] == [
        "organization_id",
        "facility_id",
    ]
    assert [element.target_fullname for element in facility_fk.elements] == [
        "platform.facilities.organization_id",
        "platform.facilities.id",
    ]

    assert [element.parent.name for element in membership_fk.elements] == [
        "organization_id",
        "triggered_by_membership_id",
    ]
    assert [element.target_fullname for element in membership_fk.elements] == [
        "identity.organization_memberships.organization_id",
        "identity.organization_memberships.id",
    ]

    assert all(
        constraint.ondelete == "RESTRICT"
        for constraint in (task_fk, facility_fk, membership_fk)
    )


def test_rerun_reference_is_tenant_and_task_scoped():
    constraints = [
        constraint
        for constraint in ReconciliationRun.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    rerun_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_reconciliation_runs_org_task_predecessor"
    )

    assert [element.parent.name for element in rerun_fk.elements] == [
        "organization_id",
        "workflow_task_id",
        "rerun_of_id",
    ]

    assert [element.target_fullname for element in rerun_fk.elements] == [
        "workflow.reconciliation_runs.organization_id",
        "workflow.reconciliation_runs.workflow_task_id",
        "workflow.reconciliation_runs.id",
    ]

    assert rerun_fk.ondelete == "RESTRICT"


def test_reconciliation_run_has_one_active_run_per_task_index():
    indexes = {index.name: index for index in ReconciliationRun.__table__.indexes}

    active_index = indexes["uq_reconciliation_runs_one_active_per_task"]

    assert active_index.unique is True
    assert tuple(column.name for column in active_index.columns) == (
        "organization_id",
        "workflow_task_id",
    )

    assert (
        str(active_index.dialect_options["postgresql"]["where"])
        == "status IN ('QUEUED', 'RUNNING')"
    )


def test_reconciliation_run_has_check_constraints():
    constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in ReconciliationRun.__table__.constraints
        if hasattr(constraint, "sqltext")
    }

    status_constraint = constraints["ck_reconciliation_runs_status"]
    assert "QUEUED" in status_constraint
    assert "RUNNING" in status_constraint
    assert "COMPLETED" in status_constraint
    assert "FAILED" in status_constraint
    assert "CANCELLED" in status_constraint

    trigger_constraint = constraints["ck_reconciliation_runs_trigger_type"]
    assert "WORKFLOW" in trigger_constraint
    assert "MANUAL" in trigger_constraint
    assert "SCHEDULED" in trigger_constraint
    assert "EVENT" in trigger_constraint

    rerun_constraint = constraints["ck_reconciliation_runs_rerun_not_self"]
    assert "rerun_of_id" in rerun_constraint
