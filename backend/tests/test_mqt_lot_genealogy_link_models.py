"""Structural tests for MQT lot genealogy link models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.mqt import LotGenealogyLink


def _unique_sets(model):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def _foreign_keys(model):
    return {
        constraint.name: constraint
        for constraint in model.__table__.constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }


def _checks(model):
    return " ".join(
        str(constraint.sqltext)
        for constraint in model.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    )


def test_lot_genealogy_link_is_registered():
    assert LotGenealogyLink.__tablename__ == "lot_genealogy_links"
    assert LotGenealogyLink.__table__.schema == "mqt"


def test_lot_genealogy_link_has_tenant_scoped_unique_constraints():
    unique_sets = _unique_sets(LotGenealogyLink)

    assert ("organization_id", "id") in unique_sets
    assert (
        "organization_id",
        "production_batch_reference_id",
        "material_lot_reference_id",
        "relationship_type_code",
    ) in unique_sets


def test_lot_genealogy_link_has_tenant_aware_parent_links():
    foreign_keys = _foreign_keys(LotGenealogyLink)

    expected = {
        "fk_lot_genealogy_links_batch": (
            ["organization_id", "production_batch_reference_id"],
            [
                "mqt.production_batch_references.organization_id",
                "mqt.production_batch_references.id",
            ],
        ),
        "fk_lot_genealogy_links_material_lot": (
            ["organization_id", "material_lot_reference_id"],
            [
                "mqt.material_lot_references.organization_id",
                "mqt.material_lot_references.id",
            ],
        ),
        "fk_lot_genealogy_links_recorder_membership": (
            ["organization_id", "recorded_by_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
        ),
    }

    for name, (parent_columns, target_columns) in expected.items():
        foreign_key = foreign_keys[name]
        assert [element.parent.name for element in foreign_key.elements] == (
            parent_columns
        )
        assert [element.target_fullname for element in foreign_key.elements] == (
            target_columns
        )
        assert foreign_key.ondelete == "RESTRICT"


def test_lot_genealogy_link_has_controlled_relationship_types():
    checks = _checks(LotGenealogyLink)

    assert "INPUT_CONSUMPTION" in checks
    assert "OUTPUT_PRODUCTION" in checks


def test_lot_genealogy_link_requires_positive_quantity_and_unit():
    columns = LotGenealogyLink.__table__.columns
    checks = _checks(LotGenealogyLink)

    assert columns.quantity.nullable is False
    assert str(columns.quantity.type) == "NUMERIC(18, 6)"
    assert columns.unit_of_measure_code.nullable is False
    assert columns.recorded_at.nullable is False
    assert "quantity" in checks
    assert "unit_of_measure_code" in checks


def test_lot_genealogy_link_has_optional_source_snapshot():
    column = LotGenealogyLink.__table__.columns.source_snapshot

    assert isinstance(column.type, JSONB)
    assert column.nullable is True


def test_lot_genealogy_link_allows_optional_recording_membership():
    column = LotGenealogyLink.__table__.columns.recorded_by_membership_id

    assert column.nullable is True


def test_lot_genealogy_link_enforces_one_producing_batch_per_output_lot():
    indexes = [index for index in LotGenealogyLink.__table__.indexes if index.unique]

    output_indexes = [
        index
        for index in indexes
        if tuple(column.name for column in index.columns)
        == ("organization_id", "material_lot_reference_id")
    ]

    assert len(output_indexes) == 1
    assert "OUTPUT_PRODUCTION" in str(
        output_indexes[0].dialect_options["postgresql"]["where"]
    )


def test_lot_genealogy_link_has_operational_indexes():
    indexes = {
        tuple(column.name for column in index.columns)
        for index in LotGenealogyLink.__table__.indexes
    }

    assert (
        "organization_id",
        "production_batch_reference_id",
        "relationship_type_code",
    ) in indexes
    assert (
        "organization_id",
        "material_lot_reference_id",
        "relationship_type_code",
    ) in indexes
