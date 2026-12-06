"""Tests for typed MQT external reference models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.mqt import (
    MaterialLotReference,
    ProductionBatchReference,
    ProductReference,
)

MQT_REFERENCE_MODELS = (
    ProductReference,
    MaterialLotReference,
    ProductionBatchReference,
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


def test_mqt_reference_models_are_registered():
    assert {model.__tablename__ for model in MQT_REFERENCE_MODELS} == {
        "product_references",
        "material_lot_references",
        "production_batch_references",
    }
    assert all(model.__table__.schema == "mqt" for model in MQT_REFERENCE_MODELS)


def test_each_reference_has_tenant_identity_and_external_object_link():
    for model in MQT_REFERENCE_MODELS:
        table = model.__table__

        assert {
            "id",
            "organization_id",
            "business_object_reference_id",
        } <= set(table.columns.keys())

        assert ("organization_id", "id") in _unique_sets(model)
        assert (
            "organization_id",
            "business_object_reference_id",
        ) in _unique_sets(model)

        object_fk = next(
            fk for fk in _foreign_keys(model) if fk.name.endswith("_object")
        )

        assert [element.parent.name for element in object_fk.elements] == [
            "organization_id",
            "business_object_reference_id",
        ]
        assert [element.target_fullname for element in object_fk.elements] == [
            "platform.business_object_references.organization_id",
            "platform.business_object_references.id",
        ]
        assert object_fk.ondelete == "RESTRICT"


def test_product_reference_has_shared_product_types_and_org_code_uniqueness():
    assert (
        "organization_id",
        "product_code",
    ) in _unique_sets(ProductReference)

    checks = " ".join(_check_constraints(ProductReference))
    assert "FINISHED_GOOD" in checks
    assert "RAW_MATERIAL" in checks
    assert "PACKAGING" in checks

    columns = ProductReference.__table__.columns
    assert columns.product_code.type.length == 100
    assert columns.product_name.type.length == 255
    assert columns.base_unit_of_measure_code.nullable is False


def test_material_lot_has_tenant_aware_product_and_facility_links():
    foreign_keys = _foreign_keys(MaterialLotReference)

    expected = {
        "fk_material_lot_references_product": (
            ["organization_id", "product_reference_id"],
            [
                "mqt.product_references.organization_id",
                "mqt.product_references.id",
            ],
        ),
        "fk_material_lot_references_facility": (
            ["organization_id", "facility_id"],
            [
                "platform.facilities.organization_id",
                "platform.facilities.id",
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

    assert MaterialLotReference.__table__.c.facility_id.nullable is True
    assert (
        "organization_id",
        "product_reference_id",
        "lot_number",
    ) in _unique_sets(MaterialLotReference)

    checks = " ".join(_check_constraints(MaterialLotReference))
    assert "expiry_date" in checks
    assert "manufactured_date" in checks


def test_production_batch_has_external_order_and_facility_links():
    foreign_keys = _foreign_keys(ProductionBatchReference)

    production_order_fk = next(
        fk
        for fk in foreign_keys
        if fk.name == "fk_production_batch_references_production_order"
    )
    assert [element.parent.name for element in production_order_fk.elements] == [
        "organization_id",
        "production_order_business_object_reference_id",
    ]
    assert [element.target_fullname for element in production_order_fk.elements] == [
        "platform.business_object_references.organization_id",
        "platform.business_object_references.id",
    ]
    assert production_order_fk.ondelete == "RESTRICT"

    facility_fk = next(
        fk
        for fk in foreign_keys
        if fk.name == "fk_production_batch_references_facility"
    )
    assert [element.parent.name for element in facility_fk.elements] == [
        "organization_id",
        "facility_id",
    ]
    assert [element.target_fullname for element in facility_fk.elements] == [
        "platform.facilities.organization_id",
        "platform.facilities.id",
    ]
    assert facility_fk.ondelete == "RESTRICT"

    assert ProductionBatchReference.__table__.c.facility_id.nullable is False
    assert (
        "organization_id",
        "production_order_business_object_reference_id",
    ) in _unique_sets(ProductionBatchReference)
    assert (
        "organization_id",
        "batch_number",
    ) in _unique_sets(ProductionBatchReference)


def test_production_batch_snapshots_and_quantity_use_approved_types():
    columns = ProductionBatchReference.__table__.columns

    assert isinstance(columns.formula_snapshot.type, JSONB)
    assert columns.formula_snapshot.nullable is False
    assert isinstance(columns.packaging_configuration_snapshot.type, JSONB)
    assert columns.packaging_configuration_snapshot.nullable is False

    assert columns.produced_quantity.type.precision == 18
    assert columns.produced_quantity.type.scale == 6
    assert columns.produced_quantity.nullable is True
    assert columns.unit_of_measure_code.nullable is True

    checks = " ".join(_check_constraints(ProductionBatchReference))
    assert "produced_quantity" in checks
    assert "unit_of_measure_code" in checks
    assert "production_completed_at" in checks
    assert "production_started_at" in checks


def test_source_snapshots_are_optional_jsonb():
    for model in MQT_REFERENCE_MODELS:
        column = model.__table__.c.source_snapshot
        assert isinstance(column.type, JSONB)
        assert column.nullable is True
