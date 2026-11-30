from sqlalchemy import ForeignKeyConstraint

from enterprise_flow_ai_api.models.workflow.reconciliation_result_object import (
    ReconciliationResultObject,
)


def test_reconciliation_result_object_has_expected_columns():
    columns = ReconciliationResultObject.__table__.columns

    assert set(columns.keys()) == {
        "organization_id",
        "reconciliation_result_id",
        "business_object_reference_id",
        "created_at",
    }


def test_reconciliation_result_object_has_composite_primary_key():
    primary_key_columns = [
        column.name
        for column in ReconciliationResultObject.__table__.primary_key.columns
    ]

    assert primary_key_columns == [
        "organization_id",
        "reconciliation_result_id",
        "business_object_reference_id",
    ]


def test_reconciliation_result_object_has_tenant_scoped_result_fk():
    foreign_keys = [
        constraint
        for constraint in ReconciliationResultObject.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    result_fk = next(
        constraint
        for constraint in foreign_keys
        if constraint.name == "fk_reconciliation_result_objects_result"
    )

    assert [column.name for column in result_fk.columns] == [
        "organization_id",
        "reconciliation_result_id",
    ]
    assert [element.target_fullname for element in result_fk.elements] == [
        "workflow.reconciliation_results.organization_id",
        "workflow.reconciliation_results.id",
    ]
    assert result_fk.ondelete == "RESTRICT"


def test_reconciliation_result_object_has_tenant_scoped_business_object_fk():
    foreign_keys = [
        constraint
        for constraint in ReconciliationResultObject.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    business_object_fk = next(
        constraint
        for constraint in foreign_keys
        if constraint.name == "fk_reconciliation_result_objects_business_object"
    )

    assert [column.name for column in business_object_fk.columns] == [
        "organization_id",
        "business_object_reference_id",
    ]
    assert [element.target_fullname for element in business_object_fk.elements] == [
        "platform.business_object_references.organization_id",
        "platform.business_object_references.id",
    ]
    assert business_object_fk.ondelete == "RESTRICT"


def test_reconciliation_result_object_has_business_object_lookup_index():
    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in ReconciliationResultObject.__table__.indexes
    }

    assert indexes["ix_reconciliation_result_objects_business_object"] == (
        "organization_id",
        "business_object_reference_id",
    )


def test_reconciliation_result_object_has_no_primary_flag():
    columns = ReconciliationResultObject.__table__.columns

    assert "is_primary" not in columns
