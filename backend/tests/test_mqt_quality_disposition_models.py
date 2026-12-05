"""Structural tests for MQT quality disposition models."""

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from enterprise_flow_ai_api.models.mqt import QualityDisposition, QualityHold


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


def test_quality_disposition_is_registered():
    assert QualityDisposition.__tablename__ == "quality_dispositions"
    assert QualityDisposition.__table__.schema == "mqt"


def test_quality_disposition_has_one_pending_per_nonconformance():
    pending_index = next(
        index
        for index in QualityDisposition.__table__.indexes
        if index.name == "uq_quality_dispositions_one_pending_per_nonconformance"
    )

    assert pending_index.unique is True
    assert tuple(column.name for column in pending_index.columns) == (
        "organization_id",
        "nonconformance_id",
    )
    assert (
        str(pending_index.dialect_options["postgresql"]["where"])
        == "status = 'PENDING_APPROVAL'"
    )


def test_quality_disposition_has_one_approval_request():
    assert (
        "organization_id",
        "approval_request_id",
    ) in _unique_sets(QualityDisposition)


def test_quality_disposition_has_tenant_aware_parent_links():
    foreign_keys = _foreign_keys(QualityDisposition)

    expected = {
        "fk_quality_dispositions_object": (
            ["organization_id", "business_object_reference_id"],
            [
                "platform.business_object_references.organization_id",
                "platform.business_object_references.id",
            ],
        ),
        "fk_quality_dispositions_nonconformance": (
            ["organization_id", "nonconformance_id"],
            [
                "mqt.nonconformances.organization_id",
                "mqt.nonconformances.id",
            ],
        ),
        "fk_quality_dispositions_approval_request": (
            ["organization_id", "approval_request_id"],
            [
                "workflow.approval_requests.organization_id",
                "workflow.approval_requests.id",
            ],
        ),
        "fk_quality_dispositions_proposer_membership": (
            ["organization_id", "proposed_by_membership_id"],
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


def test_quality_disposition_has_typed_hold_reference_identity():
    assert (
        "organization_id",
        "nonconformance_id",
        "id",
    ) in _unique_sets(QualityDisposition)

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


def test_quality_disposition_has_controlled_codes_and_statuses():
    checks = _checks(QualityDisposition)

    for value in (
        "RELEASE",
        "REWORK",
        "SCRAP",
        "RETURN_TO_SUPPLIER",
        "HOLD",
        "PENDING_APPROVAL",
        "APPROVED",
        "REJECTED",
    ):
        assert value in checks


def test_quality_disposition_requires_rationale_and_evidence():
    columns = QualityDisposition.__table__.columns

    assert columns.rationale.nullable is False
    assert isinstance(columns.evidence_snapshot.type, JSONB)
    assert columns.evidence_snapshot.nullable is False


def test_quality_disposition_decision_state_is_consistent():
    checks = _checks(QualityDisposition)

    assert "PENDING_APPROVAL" in checks
    assert "APPROVED" in checks
    assert "REJECTED" in checks
    assert "decided_at" in checks


def test_quality_hold_release_state_uses_typed_disposition_id():
    columns = QualityHold.__table__.columns
    assert "release_quality_disposition_id" in columns
    assert columns.release_quality_disposition_id.nullable is True
    assert "release_disposition_business_object_reference_id" not in columns

    checks = _checks(QualityHold)
    assert "ACTIVE" in checks
    assert "RELEASED" in checks
    assert "release_quality_disposition_id" in checks
