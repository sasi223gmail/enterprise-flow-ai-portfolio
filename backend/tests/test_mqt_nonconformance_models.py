"""Structural tests for MQT nonconformance and quality hold models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.mqt import (
    Nonconformance,
    QualityHold,
    QualityInspection,
)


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


def test_nonconformance_and_hold_models_are_registered():
    assert Nonconformance.__tablename__ == "nonconformances"
    assert QualityHold.__tablename__ == "quality_holds"
    assert Nonconformance.__table__.schema == "mqt"
    assert QualityHold.__table__.schema == "mqt"


def test_inspection_has_composite_batch_identity():
    assert (
        "organization_id",
        "production_batch_reference_id",
        "id",
    ) in _unique_sets(QualityInspection)


def test_nonconformance_has_tenant_and_batch_inspection_links():
    foreign_keys = _foreign_keys(Nonconformance)

    batch_inspection = foreign_keys["fk_nonconformances_batch_inspection"]
    assert [element.parent.name for element in batch_inspection.elements] == [
        "organization_id",
        "production_batch_reference_id",
        "quality_inspection_id",
    ]
    assert [element.target_fullname for element in batch_inspection.elements] == [
        "mqt.quality_inspections.organization_id",
        "mqt.quality_inspections.production_batch_reference_id",
        "mqt.quality_inspections.id",
    ]
    assert batch_inspection.ondelete == "RESTRICT"


def test_nonconformance_has_one_record_per_inspection():
    assert (
        "organization_id",
        "quality_inspection_id",
    ) in _unique_sets(Nonconformance)


def test_nonconformance_has_batch_identity_for_hold_reference():
    assert (
        "organization_id",
        "production_batch_reference_id",
        "id",
    ) in _unique_sets(Nonconformance)


def test_nonconformance_evidence_is_required_jsonb():
    column = Nonconformance.__table__.columns.failure_evidence_snapshot
    assert isinstance(column.type, JSONB)
    assert column.nullable is False


def test_nonconformance_has_controlled_codes():
    checks = _checks(Nonconformance)
    for code in (
        "OPEN",
        "DISPOSITION_PENDING",
        "SPECIFICATION_FAILURE",
        "CRITICAL",
    ):
        assert code in checks


def test_quality_hold_has_one_per_nonconformance():
    assert (
        "organization_id",
        "nonconformance_id",
    ) in _unique_sets(QualityHold)


def test_quality_hold_enforces_same_batch_as_nonconformance():
    foreign_key = _foreign_keys(QualityHold)["fk_quality_holds_batch_nonconformance"]
    assert [element.parent.name for element in foreign_key.elements] == [
        "organization_id",
        "production_batch_reference_id",
        "nonconformance_id",
    ]
    assert [element.target_fullname for element in foreign_key.elements] == [
        "mqt.nonconformances.organization_id",
        "mqt.nonconformances.production_batch_reference_id",
        "mqt.nonconformances.id",
    ]
    assert foreign_key.ondelete == "RESTRICT"


def test_quality_hold_requires_disposition_reference_when_released():
    column = QualityHold.__table__.columns["release_quality_disposition_id"]
    assert column.nullable is True

    checks = _checks(QualityHold)
    assert "ACTIVE" in checks
    assert "RELEASED" in checks
    assert "released_at" in checks
    assert "released_by_membership_id" in checks
    assert "release_quality_disposition_id" in checks


def test_quality_hold_release_disposition_is_tenant_aware():
    foreign_key = _foreign_keys(QualityHold)["fk_quality_holds_release_disposition"]
    assert [element.parent.name for element in foreign_key.elements] == [
        "organization_id",
        "nonconformance_id",
        "release_quality_disposition_id",
    ]
    assert [element.target_fullname for element in foreign_key.elements] == [
        "mqt.quality_dispositions.organization_id",
        "mqt.quality_dispositions.nonconformance_id",
        "mqt.quality_dispositions.id",
    ]
    assert foreign_key.ondelete == "RESTRICT"
