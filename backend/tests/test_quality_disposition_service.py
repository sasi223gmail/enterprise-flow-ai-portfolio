"""Unit tests for quality disposition proposal service."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.models.mqt import QualityDisposition
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.workflow.approval_assignment import (
    ApprovalAssignment,
)
from enterprise_flow_ai_api.models.workflow.approval_request import ApprovalRequest
from enterprise_flow_ai_api.services.mqt import quality_disposition_service as service


def make_nonconformance(**overrides):
    values = {
        "id": uuid4(),
        "organization_id": uuid4(),
        "production_batch_reference_id": uuid4(),
        "nonconformance_number": "NC-1001",
        "status": "OPEN",
        "reason_code": "SPECIFICATION_FAILURE",
        "severity_code": "HIGH",
        "description": "Failed internal specification",
        "detected_at": datetime.now(UTC),
        "failure_evidence_snapshot": {"measurement": "PH", "value": "4.2"},
        "source_snapshot": {"source": "inspection"},
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_hold(organization_id, nonconformance_id):
    return SimpleNamespace(
        id=uuid4(),
        organization_id=organization_id,
        nonconformance_id=nonconformance_id,
        hold_number="HOLD-1001",
        hold_reason_code="FAILED_INSPECTION",
        hold_description="Batch held after failed inspection",
        placed_at=datetime.now(UTC),
    )


def make_membership(*, user_id=None, service_principal_id=None):
    return SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        service_principal_id=service_principal_id,
        status="ACTIVE",
    )


def make_policy_version(organization_id):
    return SimpleNamespace(
        id=uuid4(),
        organization_id=organization_id,
        version_number=1,
        policy_data={"reviewer_membership_id": str(uuid4())},
    )


def test_rejects_unsupported_disposition_without_database_access():
    db = Mock()

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="Unsupported quality disposition",
    ):
        service.propose_quality_disposition(
            db,
            organization_id=uuid4(),
            nonconformance_id=uuid4(),
            proposer_membership_id=uuid4(),
            disposition_code="DISCARD",
            rationale="Invalid disposition",
        )

    db.scalar.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize("rationale", ["", "   ", "x" * 2001, None])
def test_rejects_invalid_rationale_without_database_access(rationale):
    db = Mock()

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="rationale",
    ):
        service.propose_quality_disposition(
            db,
            organization_id=uuid4(),
            nonconformance_id=uuid4(),
            proposer_membership_id=uuid4(),
            disposition_code="RELEASE",
            rationale=rationale,
        )

    db.scalar.assert_not_called()
    db.add.assert_not_called()


def test_rejects_inactive_organization():
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="active organization",
    ):
        service.propose_quality_disposition(
            db,
            organization_id=uuid4(),
            nonconformance_id=uuid4(),
            proposer_membership_id=uuid4(),
            disposition_code="RELEASE",
            rationale="Release after review",
        )

    db.add.assert_not_called()


def test_nonconformance_lookup_is_organization_scoped():
    organization_id = uuid4()
    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        None,
    ]

    with pytest.raises(service.QualityDispositionNotFoundError):
        service.propose_quality_disposition(
            db,
            organization_id=organization_id,
            nonconformance_id=uuid4(),
            proposer_membership_id=uuid4(),
            disposition_code="RELEASE",
            rationale="Release after review",
        )

    nonconformance_query = db.scalar.call_args_list[1].args[0]
    assert "organization_id" in str(nonconformance_query)
    assert "nonconformances.id" in str(nonconformance_query)
    db.add.assert_not_called()


@pytest.mark.parametrize("status", ["DISPOSITION_PENDING", "DISPOSITIONED", "CLOSED"])
def test_rejects_nonconformance_outside_eligible_status(status):
    organization_id = uuid4()
    nonconformance = make_nonconformance(
        organization_id=organization_id,
        status=status,
    )

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        nonconformance,
    ]

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="not eligible",
    ):
        service.propose_quality_disposition(
            db,
            organization_id=organization_id,
            nonconformance_id=nonconformance.id,
            proposer_membership_id=uuid4(),
            disposition_code="RELEASE",
            rationale="Release after review",
        )

    db.add.assert_not_called()


def test_rejects_existing_pending_disposition():
    organization_id = uuid4()
    nonconformance = make_nonconformance(organization_id=organization_id)

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        nonconformance,
        uuid4(),
    ]

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="A disposition has already been proposed for this nonconformance.",
    ):
        service.propose_quality_disposition(
            db,
            organization_id=organization_id,
            nonconformance_id=nonconformance.id,
            proposer_membership_id=uuid4(),
            disposition_code="RELEASE",
            rationale="Release after review",
        )

    pending_query = db.scalar.call_args_list[2].args[0]
    assert "PENDING_APPROVAL" in pending_query.compile().params.values()

    db.add.assert_not_called()


def test_requires_active_quality_hold():
    organization_id = uuid4()
    nonconformance = make_nonconformance(organization_id=organization_id)

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        nonconformance,
        None,
        None,
    ]

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="active quality hold",
    ):
        service.propose_quality_disposition(
            db,
            organization_id=organization_id,
            nonconformance_id=nonconformance.id,
            proposer_membership_id=uuid4(),
            disposition_code="RELEASE",
            rationale="Release after review",
        )

    db.add.assert_not_called()


def test_rejects_missing_or_inactive_proposer_membership():
    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="active organization membership",
    ):
        service._require_active_membership(
            db,
            organization_id=uuid4(),
            membership_id=uuid4(),
        )


def test_autouser_must_be_the_active_global_service_principal(monkeypatch):
    organization_id = uuid4()
    membership = make_membership(service_principal_id=uuid4())

    db = Mock()
    db.scalar.return_value = None

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="active AutoUser",
    ):
        service._validate_proposer(
            db,
            organization_id=organization_id,
            membership=membership,
            facility_id=uuid4(),
        )

    db.get.assert_not_called()


def test_active_autouser_requires_proposal_permission(monkeypatch):
    organization_id = uuid4()
    membership = make_membership(service_principal_id=uuid4())
    facility_id = uuid4()

    db = Mock()
    db.scalar.return_value = SimpleNamespace(
        id=membership.service_principal_id,
        code="AUTOUSER",
        status="ACTIVE",
    )

    monkeypatch.setattr(service, "_has_permission", lambda *args, **kwargs: False)

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="quality.dispositions.propose",
    ):
        service._validate_proposer(
            db,
            organization_id=organization_id,
            membership=membership,
            facility_id=facility_id,
        )


def test_human_proposer_must_have_active_user_and_proposal_permission(monkeypatch):
    organization_id = uuid4()
    user_id = uuid4()
    facility_id = uuid4()
    membership = make_membership(user_id=user_id)

    db = Mock()
    db.get.return_value = SimpleNamespace(id=user_id, status="ACTIVE")
    permission_checks = []

    def has_permission(*args, **kwargs):
        permission_checks.append(kwargs)
        return True

    monkeypatch.setattr(service, "_has_permission", has_permission)

    service._validate_proposer(
        db,
        organization_id=organization_id,
        membership=membership,
        facility_id=facility_id,
    )

    assert len(permission_checks) == 1
    assert permission_checks[0]["facility_id"] == facility_id
    assert permission_checks[0]["permission_code"] == ("quality.dispositions.propose")


def test_reviewer_must_be_a_different_active_human_with_approval_permission(
    monkeypatch,
):
    organization_id = uuid4()
    proposer_id = uuid4()
    reviewer_user_id = uuid4()
    reviewer = make_membership(user_id=reviewer_user_id)
    policy_version = SimpleNamespace(
        policy_data={"reviewer_membership_id": str(reviewer.id)}
    )
    facility_id = uuid4()

    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: reviewer,
    )
    monkeypatch.setattr(service, "_has_permission", lambda *args, **kwargs: True)

    db = Mock()
    db.get.return_value = SimpleNamespace(
        id=reviewer_user_id,
        status="ACTIVE",
    )

    result = service._resolve_reviewer(
        db,
        organization_id=organization_id,
        policy_version=policy_version,
        proposer_membership_id=proposer_id,
        facility_id=facility_id,
    )

    assert result is reviewer


def test_reviewer_cannot_be_the_proposer():
    proposer_id = uuid4()
    policy_version = SimpleNamespace(
        policy_data={"reviewer_membership_id": str(proposer_id)}
    )

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="cannot approve their own",
    ):
        service._resolve_reviewer(
            Mock(),
            organization_id=uuid4(),
            policy_version=policy_version,
            proposer_membership_id=proposer_id,
            facility_id=uuid4(),
        )


def test_reviewer_policy_requires_valid_membership_uuid():
    policy_version = SimpleNamespace(
        policy_data={"reviewer_membership_id": "not-a-uuid"}
    )

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="valid reviewer_membership_id UUID",
    ):
        service._resolve_reviewer(
            Mock(),
            organization_id=uuid4(),
            policy_version=policy_version,
            proposer_membership_id=uuid4(),
            facility_id=uuid4(),
        )


def test_reviewer_must_be_human_not_service_principal(monkeypatch):
    reviewer = make_membership(service_principal_id=uuid4())
    policy_version = SimpleNamespace(
        policy_data={"reviewer_membership_id": str(reviewer.id)}
    )

    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: reviewer,
    )

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="must be a human",
    ):
        service._resolve_reviewer(
            Mock(),
            organization_id=uuid4(),
            policy_version=policy_version,
            proposer_membership_id=uuid4(),
            facility_id=uuid4(),
        )


def test_rejects_policy_without_published_version():
    organization_id = uuid4()
    policy = SimpleNamespace(id=uuid4())

    db = Mock()
    db.scalar.return_value = policy
    db.scalars.return_value.all.return_value = []

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="no published version",
    ):
        service._resolve_published_policy(
            db,
            organization_id=organization_id,
        )


def test_successful_proposal_creates_three_records_and_snapshots_evidence(
    monkeypatch,
):
    organization_id = uuid4()
    proposer_id = uuid4()
    reviewer_id = uuid4()
    facility_id = uuid4()

    nonconformance = make_nonconformance(organization_id=organization_id)
    hold = make_hold(organization_id, nonconformance.id)
    proposer = make_membership(user_id=uuid4())
    proposer.id = proposer_id
    reviewer = make_membership(user_id=uuid4())
    reviewer.id = reviewer_id
    policy_version = make_policy_version(organization_id)
    policy_version.policy_data = {"reviewer_membership_id": str(reviewer_id)}

    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: proposer,
    )
    validate_proposer = Mock()
    monkeypatch.setattr(service, "_validate_proposer", validate_proposer)
    monkeypatch.setattr(
        service,
        "_resolve_published_policy",
        lambda *args, **kwargs: policy_version,
    )
    monkeypatch.setattr(
        service,
        "_resolve_reviewer",
        lambda *args, **kwargs: reviewer,
    )

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        nonconformance,
        None,
        hold,
        facility_id,
    ]

    def assign_generated_ids():
        for call in db.add.call_args_list:
            record = call.args[0]
            if hasattr(record, "id") and record.id is None:
                record.id = uuid4()

    db.flush.side_effect = assign_generated_ids

    result = service.propose_quality_disposition(
        db,
        organization_id=organization_id,
        nonconformance_id=nonconformance.id,
        proposer_membership_id=proposer_id,
        disposition_code="RELEASE",
        rationale="All failed measurements have been reviewed.",
    )

    pending_query = db.scalar.call_args_list[2].args[0]
    assert "PENDING_APPROVAL" in pending_query.compile().params.values()

    validate_proposer.assert_called_once()
    assert validate_proposer.call_args.kwargs["facility_id"] == facility_id

    records = [call.args[0] for call in db.add.call_args_list]

    reference = next(
        record for record in records if isinstance(record, BusinessObjectReference)
    )
    approval_request = next(
        record for record in records if isinstance(record, ApprovalRequest)
    )
    assignment = next(
        record for record in records if isinstance(record, ApprovalAssignment)
    )
    disposition = next(
        record for record in records if isinstance(record, QualityDisposition)
    )

    assert reference.organization_id == organization_id
    assert reference.object_type_code == "QUALITY_DISPOSITION"

    assert approval_request.organization_id == organization_id
    assert approval_request.status == "PENDING"
    assert approval_request.requested_by_membership_id == proposer_id
    assert approval_request.business_object_reference_id == reference.id

    assert assignment.assigned_to_membership_id == reviewer_id
    assert assignment.assigned_by_membership_id == proposer_id
    assert assignment.status == "PENDING"

    assert disposition.organization_id == organization_id
    assert disposition.disposition_code == "RELEASE"
    assert disposition.status == "PENDING_APPROVAL"
    assert disposition.business_object_reference_id == reference.id
    assert disposition.approval_request_id == approval_request.id
    assert disposition.proposed_by_membership_id == proposer_id
    assert disposition.evidence_snapshot["nonconformance"]["number"] == (
        nonconformance.nonconformance_number
    )
    assert disposition.evidence_snapshot["quality_hold"]["hold_number"] == (
        hold.hold_number
    )

    assert nonconformance.status == "DISPOSITION_PENDING"
    assert result.organization_id == organization_id
    assert result.disposition_id == disposition.id
    assert result.approval_request_id == approval_request.id
    assert result.approval_assignment_id == assignment.id
    assert result.reviewer_membership_id == reviewer_id

    assert db.flush.call_count == 3
    db.commit.assert_not_called()


def test_successful_proposal_preserves_original_failure_evidence(
    monkeypatch,
):
    organization_id = uuid4()
    proposer_id = uuid4()
    facility_id = uuid4()

    original_failure_snapshot = {"measurement": "PH", "value": "4.2"}
    nonconformance = make_nonconformance(
        organization_id=organization_id,
        failure_evidence_snapshot=original_failure_snapshot,
    )
    hold = make_hold(organization_id, nonconformance.id)
    proposer = make_membership(user_id=uuid4())
    reviewer = make_membership(user_id=uuid4())
    policy_version = make_policy_version(organization_id)

    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: proposer,
    )
    monkeypatch.setattr(service, "_validate_proposer", Mock())
    monkeypatch.setattr(
        service,
        "_resolve_published_policy",
        lambda *args, **kwargs: policy_version,
    )
    monkeypatch.setattr(
        service,
        "_resolve_reviewer",
        lambda *args, **kwargs: reviewer,
    )

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        nonconformance,
        None,
        hold,
        facility_id,
    ]

    service.propose_quality_disposition(
        db,
        organization_id=organization_id,
        nonconformance_id=nonconformance.id,
        proposer_membership_id=proposer_id,
        disposition_code="REWORK",
        rationale="Rework approved for review.",
    )

    disposition = next(
        call.args[0]
        for call in db.add.call_args_list
        if isinstance(call.args[0], QualityDisposition)
    )

    assert disposition.evidence_snapshot["nonconformance"]["failure_evidence"] == (
        original_failure_snapshot
    )
    assert nonconformance.failure_evidence_snapshot == original_failure_snapshot


def test_proposal_service_never_commits_the_callers_transaction(monkeypatch):
    organization_id = uuid4()
    proposer_id = uuid4()
    nonconformance = make_nonconformance(organization_id=organization_id)
    hold = make_hold(organization_id, nonconformance.id)

    proposer = make_membership(user_id=uuid4())
    reviewer = make_membership(user_id=uuid4())
    policy_version = make_policy_version(organization_id)

    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: proposer,
    )
    monkeypatch.setattr(service, "_validate_proposer", Mock())
    monkeypatch.setattr(
        service,
        "_resolve_published_policy",
        lambda *args, **kwargs: policy_version,
    )
    monkeypatch.setattr(
        service,
        "_resolve_reviewer",
        lambda *args, **kwargs: reviewer,
    )

    db = Mock()
    db.scalar.side_effect = [
        SimpleNamespace(status="ACTIVE"),
        nonconformance,
        None,
        hold,
        uuid4(),
    ]

    service.propose_quality_disposition(
        db,
        organization_id=organization_id,
        nonconformance_id=nonconformance.id,
        proposer_membership_id=proposer_id,
        disposition_code="HOLD",
        rationale="Maintain hold pending disposition review.",
    )

    db.commit.assert_not_called()
    db.rollback.assert_not_called()
    db.flush.assert_called()
