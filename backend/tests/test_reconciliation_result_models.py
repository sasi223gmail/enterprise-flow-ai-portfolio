from sqlalchemy import ForeignKeyConstraint

from enterprise_flow_ai_api.models.workflow.reconciliation_result import (
    ReconciliationResult,
)


def test_reconciliation_result_has_expected_columns():
    columns = ReconciliationResult.__table__.columns

    expected = {
        "id",
        "organization_id",
        "reconciliation_run_id",
        "check_code",
        "outcome",
        "reason_code",
        "exception_category_code",
        "reason_details",
        "evidence_snapshot",
        "created_at",
    }

    assert expected == set(columns.keys())


def test_reconciliation_result_required_and_optional_fields():
    columns = ReconciliationResult.__table__.columns

    required = [
        "organization_id",
        "reconciliation_run_id",
        "check_code",
        "outcome",
        "reason_code",
        "evidence_snapshot",
        "created_at",
    ]

    optional = [
        "exception_category_code",
        "reason_details",
    ]

    for column_name in required:
        assert columns[column_name].nullable is False

    for column_name in optional:
        assert columns[column_name].nullable is True


def test_reconciliation_result_has_tenant_scoped_run_foreign_key():
    foreign_keys = [
        constraint
        for constraint in ReconciliationResult.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    run_fk = next(
        constraint
        for constraint in foreign_keys
        if constraint.name == "fk_reconciliation_results_run"
    )

    assert [column.name for column in run_fk.columns] == [
        "organization_id",
        "reconciliation_run_id",
    ]
    assert [element.target_fullname for element in run_fk.elements] == [
        "workflow.reconciliation_runs.organization_id",
        "workflow.reconciliation_runs.id",
    ]
    assert run_fk.ondelete == "RESTRICT"


def test_reconciliation_result_has_unique_tenant_id():
    constraints = {
        constraint.name: constraint
        for constraint in ReconciliationResult.__table__.constraints
    }

    unique_constraint = constraints["uq_reconciliation_results_org_id"]

    assert [column.name for column in unique_constraint.columns] == [
        "organization_id",
        "id",
    ]


def test_reconciliation_result_has_controlled_outcome_values():
    constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in ReconciliationResult.__table__.constraints
        if hasattr(constraint, "sqltext")
    }

    outcome_constraint = constraints[
        "ck_reconciliation_results_ck_reconciliation_results_outcome"
    ]

    for outcome in (
        "PASSED",
        "FAILED",
        "INCOMPLETE",
        "ERROR",
        "REVIEW_REQUIRED",
    ):
        assert outcome in outcome_constraint


def test_reconciliation_result_has_controlled_reason_codes():
    constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in ReconciliationResult.__table__.constraints
        if hasattr(constraint, "sqltext")
    }

    reason_constraint = constraints[
        "ck_reconciliation_results_ck_reconciliation_results_reason_code"
    ]

    for reason in (
        "MATCHED",
        "AMOUNT_MISMATCH",
        "QUANTITY_MISMATCH",
        "IDENTITY_MISMATCH",
        "MISSING_SOURCE_RECORD",
        "MISSING_REQUIRED_DATA",
        "DUPLICATE_RECORD",
        "CURRENCY_MISMATCH",
        "POLICY_VIOLATION",
        "AMBIGUOUS_MATCH",
        "TECHNICAL_ERROR",
        "OTHER",
    ):
        assert reason in reason_constraint


def test_reconciliation_result_has_controlled_exception_categories():
    constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in ReconciliationResult.__table__.constraints
        if hasattr(constraint, "sqltext")
    }

    category_constraint = constraints[
        "ck_reconciliation_results_ck_reconciliation_results_exception_category"
    ]

    for category in (
        "WEIGHT_VARIANCE",
        "PRODUCT_MISMATCH",
        "CUSTOMER_DATA_ERROR",
        "PRICING_VARIANCE",
        "QUANTITY_VARIANCE",
        "DOCUMENT_MISMATCH",
        "DATE_VARIANCE",
        "OTHER",
    ):
        assert category in category_constraint


def test_reconciliation_result_has_lookup_indexes():
    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in ReconciliationResult.__table__.indexes
    }

    assert indexes["ix_reconciliation_results_run"] == (
        "organization_id",
        "reconciliation_run_id",
    )
    assert indexes["ix_reconciliation_results_run_outcome"] == (
        "organization_id",
        "reconciliation_run_id",
        "outcome",
    )
