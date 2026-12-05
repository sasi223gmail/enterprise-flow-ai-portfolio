"""Tests for the shared BusinessException ORM model."""

import pytest
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

from enterprise_flow_ai_api.models.platform import BusinessException
from enterprise_flow_ai_api.models.platform.business_exception import (
    _prevent_domain_code_change,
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


def test_business_exception_metadata_and_schema():
    table = BusinessException.__table__

    assert table.schema == "platform"
    assert table.name == "business_exceptions"

    expected_columns = {
        "id",
        "organization_id",
        "facility_id",
        "exception_code",
        "domain_code",
        "title",
        "description",
        "category",
        "severity",
        "status",
        "source_system_code",
        "source_record_type",
        "source_record_id",
        "correlation_id",
        "detected_at",
        "resolved_at",
        "created_at",
        "updated_at",
    }

    assert expected_columns.issubset(table.columns.keys())


def test_business_exception_has_tenant_scoped_candidate_keys():
    unique_sets = _unique_column_sets(BusinessException)

    assert ("organization_id", "id") in unique_sets
    assert ("organization_id", "exception_code") in unique_sets
    assert (
        "organization_id",
        "source_system_code",
        "source_record_type",
        "source_record_id",
    ) not in unique_sets


def test_business_exception_has_tenant_aware_facility_foreign_key():
    constraints = [
        constraint
        for constraint in BusinessException.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]

    facility_fk = next(
        constraint
        for constraint in constraints
        if constraint.name == "fk_business_exceptions_org_facility"
    )

    assert [element.parent.name for element in facility_fk.elements] == [
        "organization_id",
        "facility_id",
    ]

    assert [element.target_fullname for element in facility_fk.elements] == [
        "platform.facilities.organization_id",
        "platform.facilities.id",
    ]


def test_business_exception_has_domain_severity_and_lifecycle_checks():
    names = _check_names(BusinessException)

    assert any(name.endswith("_domain_code") for name in names)
    assert any(name.endswith("_severity") for name in names)
    assert any(name.endswith("_status") for name in names)
    assert any(name.endswith("_resolution_timestamp_consistent") for name in names)


def test_business_exception_domain_is_required_and_immutable():
    table = BusinessException.__table__

    assert table.c.domain_code.nullable is False

    exception = BusinessException(domain_code="O2C")
    exception.domain_code = "S2P"

    with pytest.raises(ValueError, match="domain_code is immutable"):
        _prevent_domain_code_change(None, None, exception)


def test_business_exception_facility_and_resolution_are_optional():
    table = BusinessException.__table__

    assert table.c.facility_id.nullable is True
    assert table.c.resolved_at.nullable is True
    assert table.c.description.nullable is True
    assert table.c.organization_id.nullable is False
    assert table.c.exception_code.nullable is False


def test_business_exception_physical_delete_is_rejected():
    from enterprise_flow_ai_api.models.platform.business_exception import (
        _prevent_business_exception_delete,
    )

    exception = BusinessException()

    with pytest.raises(ValueError, match="cannot be physically deleted"):
        _prevent_business_exception_delete(None, None, exception)
