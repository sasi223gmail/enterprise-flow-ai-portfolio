"""Structural tests for MQT corrective action models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.mqt import CorrectiveAction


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


def test_corrective_action_is_registered():
    assert CorrectiveAction.__tablename__ == "corrective_actions"
    assert CorrectiveAction.__table__.schema == "mqt"


def test_corrective_action_has_tenant_scoped_unique_constraints():
    unique_sets = _unique_sets(CorrectiveAction)

    assert ("organization_id", "id") in unique_sets
    assert ("organization_id", "business_object_reference_id") in unique_sets
    assert ("organization_id", "action_number") in unique_sets


def test_corrective_action_has_tenant_aware_parent_links():
    foreign_keys = _foreign_keys(CorrectiveAction)

    expected = {
        "fk_corrective_actions_object": (
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
        ),
        "fk_corrective_actions_nonconformance": (
            ["organization_id", "nonconformance_id"],
            [
                "mqt.nonconformances.organization_id",
                "mqt.nonconformances.id",
            ],
        ),
        "fk_corrective_actions_assignee_membership": (
            ["organization_id", "assigned_to_membership_id"],
            [
                "identity.organization_memberships.organization_id",
                "identity.organization_memberships.id",
            ],
        ),
        "fk_corrective_actions_effectiveness_checker_membership": (
            ["organization_id", "effectiveness_checked_by_membership_id"],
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


def test_corrective_action_has_controlled_codes_and_statuses():
    checks = _checks(CorrectiveAction)

    for value in (
        "CORRECTIVE",
        "PREVENTIVE",
        "OPEN",
        "IN_PROGRESS",
        "COMPLETED",
        "CANCELLED",
        "PENDING",
        "EFFECTIVE",
        "INEFFECTIVE",
    ):
        assert value in checks


def test_corrective_action_requires_core_fields():
    columns = CorrectiveAction.__table__.columns

    for name in (
        "organization_id",
        "business_object_reference_id",
        "nonconformance_id",
        "action_number",
        "action_type_code",
        "status",
        "description",
        "assigned_to_membership_id",
        "due_at",
        "effectiveness_status_code",
    ):
        assert columns[name].nullable is False


def test_corrective_action_completion_state_is_consistent():
    checks = _checks(CorrectiveAction)

    assert "COMPLETED" in checks
    assert "completed_at" in checks


def test_corrective_action_effectiveness_verification_is_consistent():
    columns = CorrectiveAction.__table__.columns
    checks = _checks(CorrectiveAction)

    assert columns.effectiveness_checked_at.nullable is True
    assert columns.effectiveness_checked_by_membership_id.nullable is True
    assert isinstance(columns.effectiveness_evidence_snapshot.type, JSONB)
    assert columns.effectiveness_evidence_snapshot.nullable is True

    assert "PENDING" in checks
    assert "EFFECTIVE" in checks
    assert "INEFFECTIVE" in checks
    assert "effectiveness_checked_at" in checks
    assert "effectiveness_checked_by_membership_id" in checks
    assert "effectiveness_evidence_snapshot" in checks


def test_corrective_action_completion_evidence_is_optional_jsonb():
    column = CorrectiveAction.__table__.columns.completion_evidence_snapshot

    assert isinstance(column.type, JSONB)
    assert column.nullable is True


def test_corrective_action_has_operational_indexes():
    indexes = {
        tuple(column.name for column in index.columns)
        for index in CorrectiveAction.__table__.indexes
    }

    assert ("organization_id", "nonconformance_id", "status") in indexes
    assert ("organization_id", "assigned_to_membership_id", "status") in indexes
