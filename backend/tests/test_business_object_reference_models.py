"""Tests for business-object references and exception associations."""

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint

from enterprise_flow_ai_api.models.platform import (
    BusinessException,
    BusinessExceptionObject,
    BusinessObjectReference,
)


def _unique_column_sets(model):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def test_business_object_reference_has_expected_columns():
    table = BusinessObjectReference.__table__

    assert table.schema == "platform"
    assert table.name == "business_object_references"

    assert set(table.columns.keys()) == {
        "id",
        "organization_id",
        "source_system_code",
        "object_type_code",
        "external_record_id",
        "created_at",
        "updated_at",
    }


def test_business_object_reference_has_tenant_scoped_identity():
    unique_sets = _unique_column_sets(BusinessObjectReference)

    assert ("organization_id", "id") in unique_sets
    assert (
        "organization_id",
        "source_system_code",
        "object_type_code",
        "external_record_id",
    ) in unique_sets


def test_business_exception_object_has_expected_columns():
    table = BusinessExceptionObject.__table__

    assert table.schema == "platform"
    assert table.name == "business_exception_objects"

    assert set(table.columns.keys()) == {
        "organization_id",
        "business_exception_id",
        "business_object_reference_id",
        "is_primary",
        "created_at",
    }

    assert table.c.is_primary.nullable is False
    assert table.c.is_primary.default.arg is False
    assert table.c.is_primary.server_default.arg.text == "false"


def test_business_exception_object_has_composite_primary_key():
    primary_key_columns = tuple(
        column.name for column in BusinessExceptionObject.__table__.primary_key.columns
    )

    assert primary_key_columns == (
        "organization_id",
        "business_exception_id",
        "business_object_reference_id",
    )


def test_business_exception_object_has_tenant_aware_foreign_keys():
    constraints = [
        constraint
        for constraint in BusinessExceptionObject.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    assert len(constraints) == 2

    exception_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_business_exception_objects_exception"
    )

    object_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_business_exception_objects_object_reference"
    )

    assert [element.parent.name for element in exception_fk.elements] == [
        "organization_id",
        "business_exception_id",
    ]

    assert [element.target_fullname for element in exception_fk.elements] == [
        "platform.business_exceptions.organization_id",
        "platform.business_exceptions.id",
    ]

    assert [element.parent.name for element in object_fk.elements] == [
        "organization_id",
        "business_object_reference_id",
    ]

    assert [element.target_fullname for element in object_fk.elements] == [
        "platform.business_object_references.organization_id",
        "platform.business_object_references.id",
    ]

    assert all(constraint.ondelete == "RESTRICT" for constraint in constraints)


def test_only_one_primary_object_per_exception_is_enforced():
    indexes = {index.name: index for index in BusinessExceptionObject.__table__.indexes}

    primary_index = indexes["uq_business_exception_objects_primary"]

    assert primary_index.unique is True
    assert tuple(column.name for column in primary_index.columns) == (
        "organization_id",
        "business_exception_id",
    )

    assert (
        str(primary_index.dialect_options["postgresql"]["where"])
        == "is_primary IS TRUE"
    )


def test_business_exception_and_object_reference_candidate_keys_exist():
    assert ("organization_id", "id") in _unique_column_sets(BusinessException)
    assert ("organization_id", "id") in _unique_column_sets(BusinessObjectReference)
