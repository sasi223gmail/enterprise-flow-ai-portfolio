"""Structural tests for MQT inspection foundation models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.mqt import (
    InspectionMeasurement,
    InspectionPlanReference,
    QualityInspection,
)

INSPECTION_MODELS = (
    InspectionPlanReference,
    QualityInspection,
    InspectionMeasurement,
)


def _unique_sets(model):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def _foreign_keys(model):
    return [
        constraint
        for constraint in model.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    ]


def _check_constraints(model):
    return [
        str(constraint.sqltext)
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    ]


def test_inspection_models_are_registered():
    assert {model.__tablename__ for model in INSPECTION_MODELS} == {
        "inspection_plan_references",
        "quality_inspections",
        "inspection_measurements",
    }
    assert all(model.__table__.schema == "mqt" for model in INSPECTION_MODELS)


def test_inspection_models_have_tenant_identity():
    for model in INSPECTION_MODELS:
        columns = model.__table__.columns
        assert {"id", "organization_id"} <= set(columns.keys())
        assert ("organization_id", "id") in _unique_sets(model)


def test_inspection_plan_has_external_object_and_product_links():
    foreign_keys = _foreign_keys(InspectionPlanReference)

    expected = {
        "fk_inspection_plan_references_object": (
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
        ),
        "fk_inspection_plan_references_product": (
            ["organization_id", "product_reference_id"],
            [
                "mqt.product_references.organization_id",
                "mqt.product_references.id",
            ],
        ),
    }

    for name, (parent_columns, target_columns) in expected.items():
        foreign_key = next(fk for fk in foreign_keys if fk.name == name)
        assert [element.parent.name for element in foreign_key.elements] == (
            parent_columns
        )
        assert [element.target_fullname for element in foreign_key.elements] == (
            target_columns
        )
        assert foreign_key.ondelete == "RESTRICT"

    assert (
        "organization_id",
        "business_object_reference_id",
    ) in _unique_sets(InspectionPlanReference)
    assert (
        "organization_id",
        "product_reference_id",
        "plan_code",
        "plan_version_code",
    ) in _unique_sets(InspectionPlanReference)


def test_inspection_plan_snapshot_and_effective_dates():
    columns = InspectionPlanReference.__table__.columns

    assert isinstance(columns.plan_snapshot.type, JSONB)
    assert columns.plan_snapshot.nullable is False
    assert isinstance(columns.source_snapshot.type, JSONB)
    assert columns.source_snapshot.nullable is True

    checks = " ".join(_check_constraints(InspectionPlanReference))
    assert "effective_to" in checks
    assert "effective_from" in checks


def test_quality_inspection_has_batch_plan_and_sampler_links():
    foreign_keys = _foreign_keys(QualityInspection)

    expected = {
        "fk_quality_inspections_batch": (
            ["organization_id", "production_batch_reference_id"],
            [
                "mqt.production_batch_references.organization_id",
                "mqt.production_batch_references.id",
            ],
        ),
        "fk_quality_inspections_plan": (
            ["organization_id", "inspection_plan_reference_id"],
            [
                "mqt.inspection_plan_references.organization_id",
                "mqt.inspection_plan_references.id",
            ],
        ),
        "fk_quality_inspections_sampler_membership": (
            ["organization_id", "sampled_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
        ),
    }

    for name, (parent_columns, target_columns) in expected.items():
        foreign_key = next(fk for fk in foreign_keys if fk.name == name)
        assert [element.parent.name for element in foreign_key.elements] == (
            parent_columns
        )
        assert [element.target_fullname for element in foreign_key.elements] == (
            target_columns
        )
        assert foreign_key.ondelete == "RESTRICT"


def test_quality_inspection_supports_multiple_samples_per_batch():
    assert (
        "organization_id",
        "production_batch_reference_id",
        "sample_sequence",
    ) in _unique_sets(QualityInspection)

    columns = QualityInspection.__table__.columns
    assert columns.sample_sequence.type.python_type is int
    assert columns.sampled_by_membership_id.nullable is False
    assert isinstance(columns.inspection_plan_snapshot.type, JSONB)
    assert columns.inspection_plan_snapshot.nullable is False
    assert isinstance(columns.customer_requirement_snapshot.type, JSONB)
    assert columns.customer_requirement_snapshot.nullable is True

    checks = " ".join(_check_constraints(QualityInspection))
    assert "sample_sequence" in checks
    assert "IN_PROGRESS" in checks
    assert "FAILED" in checks
    assert "completed_at" in checks


def test_inspection_measurement_has_tenant_aware_inspection_and_tester_links():
    foreign_keys = _foreign_keys(InspectionMeasurement)

    expected = {
        "fk_inspection_measurements_inspection": (
            ["organization_id", "quality_inspection_id"],
            [
                "mqt.quality_inspections.organization_id",
                "mqt.quality_inspections.id",
            ],
        ),
        "fk_inspection_measurements_tester_membership": (
            ["organization_id", "measured_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
        ),
    }

    for name, (parent_columns, target_columns) in expected.items():
        foreign_key = next(fk for fk in foreign_keys if fk.name == name)
        assert [element.parent.name for element in foreign_key.elements] == (
            parent_columns
        )
        assert [element.target_fullname for element in foreign_key.elements] == (
            target_columns
        )
        assert foreign_key.ondelete == "RESTRICT"


def test_inspection_measurement_result_contract():
    columns = InspectionMeasurement.__table__.columns

    assert columns.result_value_numeric.type.precision == 18
    assert columns.result_value_numeric.type.scale == 6
    assert columns.result_value_numeric.nullable is True
    assert columns.result_value_text.nullable is True
    assert isinstance(columns.requirement_snapshot.type, JSONB)
    assert columns.requirement_snapshot.nullable is False

    checks = " ".join(_check_constraints(InspectionMeasurement))
    assert "measurement_sequence" in checks
    assert "INTERNAL" in checks
    assert "CUSTOMER" in checks
    assert "PASS" in checks
    assert "FAIL" in checks
    assert "result_value_numeric" in checks
    assert "result_value_text" in checks

    assert (
        "organization_id",
        "quality_inspection_id",
        "measurement_sequence",
    ) in _unique_sets(InspectionMeasurement)
