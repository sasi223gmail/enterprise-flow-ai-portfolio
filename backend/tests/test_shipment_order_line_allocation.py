"""Tests for shipment-to-sales-order-line allocation ORM model."""

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.o2c import ShipmentOrderLineAllocation


def test_allocation_table_is_registered():
    table = ShipmentOrderLineAllocation.__table__

    assert table.name == "shipment_order_line_allocations"
    assert table.schema == "o2c"


def test_allocation_has_required_tenant_and_relationship_columns():
    table = ShipmentOrderLineAllocation.__table__

    expected_columns = {
        "id",
        "organization_id",
        "shipment_reference_id",
        "sales_order_line_reference_id",
        "allocated_quantity",
        "unit_of_measure_code",
        "source_snapshot",
        "created_at",
        "updated_at",
    }

    assert expected_columns.issubset(set(table.columns.keys()))


def test_allocation_has_tenant_aware_parent_foreign_keys():
    table = ShipmentOrderLineAllocation.__table__

    foreign_keys = {
        constraint.name: {
            (
                element.parent.name,
                element.target_fullname,
            )
            for element in constraint.elements
        }
        for constraint in table.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }

    assert foreign_keys["fk_shipment_order_line_allocations_shipment"] == {
        ("organization_id", "o2c.shipment_references.organization_id"),
        ("shipment_reference_id", "o2c.shipment_references.id"),
    }

    assert foreign_keys["fk_shipment_order_line_allocations_order_line"] == {
        (
            "organization_id",
            "o2c.sales_order_line_references.organization_id",
        ),
        (
            "sales_order_line_reference_id",
            "o2c.sales_order_line_references.id",
        ),
    }

    for constraint in table.constraints:
        if isinstance(constraint, ForeignKeyConstraint):
            assert constraint.ondelete == "RESTRICT"


def test_allocation_prevents_duplicate_shipment_order_line_pairs():
    table = ShipmentOrderLineAllocation.__table__

    unique_constraints = {
        tuple(constraint.columns.keys())
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert (
        "organization_id",
        "shipment_reference_id",
        "sales_order_line_reference_id",
    ) in unique_constraints


def test_allocation_has_tenant_candidate_key():
    table = ShipmentOrderLineAllocation.__table__

    unique_constraints = {
        tuple(constraint.columns.keys())
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert ("organization_id", "id") in unique_constraints


def test_allocated_quantity_uses_fixed_precision():
    column = ShipmentOrderLineAllocation.__table__.columns["allocated_quantity"]

    assert column.type.precision == 18
    assert column.type.scale == 6
    assert column.nullable is False


def test_allocation_uom_and_source_snapshot_are_typed():
    table = ShipmentOrderLineAllocation.__table__

    uom_column = table.columns["unit_of_measure_code"]
    snapshot_column = table.columns["source_snapshot"]

    assert uom_column.type.length == 20
    assert uom_column.nullable is False

    assert isinstance(snapshot_column.type, JSONB)
    assert snapshot_column.nullable is True


def test_allocation_requires_positive_quantity():
    table = ShipmentOrderLineAllocation.__table__

    checks = [
        str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    ]

    assert any("allocated_quantity > 0" in check for check in checks)


def test_allocation_has_parent_lookup_indexes():
    table = ShipmentOrderLineAllocation.__table__

    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in table.indexes
        if isinstance(index, Index)
    }

    assert indexes["ix_shipment_order_line_allocations_org_shipment"] == (
        "organization_id",
        "shipment_reference_id",
    )

    assert indexes["ix_shipment_order_line_allocations_org_order_line"] == (
        "organization_id",
        "sales_order_line_reference_id",
    )
