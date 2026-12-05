"""Unit tests for human quality disposition decisions."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.models.audit.audit_event import AuditEvent
from enterprise_flow_ai_api.models.workflow.approval_decision import ApprovalDecision
from enterprise_flow_ai_api.services.mqt import quality_disposition_service as service


def make_decision_context(*, disposition_code="RELEASE"):
    organization_id = uuid4()
    reviewer_id = uuid4()
    proposer_id = uuid4()
    user_id = uuid4()
    disposition_id = uuid4()
    request_id = uuid4()
    assignment_id = uuid4()
    nonconformance_id = uuid4()
    facility_id = uuid4()

    nonconformance = SimpleNamespace(
        id=nonconformance_id,
        organization_id=organization_id,
        production_batch_reference_id=uuid4(),
        status="DISPOSITION_PENDING",
    )
    disposition = SimpleNamespace(
        id=disposition_id,
        organization_id=organization_id,
        nonconformance_id=nonconformance_id,
        approval_request_id=request_id,
        disposition_code=disposition_code,
        status="PENDING_APPROVAL",
        decided_at=None,
    )
    approval_request = SimpleNamespace(
        id=request_id,
        organization_id=organization_id,
        requested_by_membership_id=proposer_id,
        status="PENDING",
        completed_at=None,
    )
    assignment = SimpleNamespace(
        id=assignment_id,
        organization_id=organization_id,
        approval_request_id=request_id,
        assigned_to_membership_id=reviewer_id,
        status="PENDING",
        completed_at=None,
    )
    reviewer = SimpleNamespace(
        id=reviewer_id,
        user_id=user_id,
        service_principal_id=None,
    )
    user = SimpleNamespace(id=user_id, status="ACTIVE")
    hold = SimpleNamespace(
        id=uuid4(),
        status="ACTIVE",
        released_at=None,
        released_by_membership_id=None,
        release_reason=None,
        release_quality_disposition_id=None,
    )

    db = Mock()
    scalar_results = [
        nonconformance_id,
        nonconformance,
        disposition,
        approval_request,
        assignment,
        facility_id,
    ]

    if disposition_code == "RELEASE":
        scalar_results.append(hold)

    db.scalar.side_effect = scalar_results
    db.get.return_value = user

    return SimpleNamespace(
        db=db,
        organization_id=organization_id,
        reviewer_id=reviewer_id,
        user_id=user_id,
        disposition_id=disposition_id,
        request_id=request_id,
        assignment_id=assignment_id,
        nonconformance=nonconformance,
        disposition=disposition,
        approval_request=approval_request,
        assignment=assignment,
        reviewer=reviewer,
        hold=hold,
        facility_id=facility_id,
    )


def authorize_reviewer(monkeypatch, context):
    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: context.reviewer,
    )
    monkeypatch.setattr(
        service,
        "_has_permission",
        lambda *args, **kwargs: True,
    )


def test_approved_release_completes_workflow_and_releases_hold(monkeypatch):
    context = make_decision_context()
    authorize_reviewer(monkeypatch, context)

    result = service.decide_quality_disposition(
        context.db,
        organization_id=context.organization_id,
        disposition_id=context.disposition_id,
        reviewer_membership_id=context.reviewer_id,
        decision="APPROVED",
        comments="Release approved after review.",
    )

    assert result.decision == "APPROVED"
    assert result.disposition_status == "APPROVED"
    assert result.nonconformance_status == "DISPOSITIONED"
    assert result.quality_hold_released is True

    assert context.disposition.status == "APPROVED"
    assert context.disposition.decided_at is not None
    assert context.nonconformance.status == "DISPOSITIONED"

    assert context.approval_request.status == "APPROVED"
    assert context.approval_request.completed_at is not None
    assert context.assignment.status == "COMPLETED"
    assert context.assignment.completed_at is not None

    assert context.hold.status == "RELEASED"
    assert context.hold.released_at is not None
    assert context.hold.released_by_membership_id == context.reviewer_id
    assert context.hold.release_reason == "Release approved after review."
    assert context.hold.release_quality_disposition_id == context.disposition_id

    records = [call.args[0] for call in context.db.add.call_args_list]
    decisions = [r for r in records if isinstance(r, ApprovalDecision)]
    audit_events = [r for r in records if isinstance(r, AuditEvent)]

    assert len(decisions) == 1
    assert decisions[0].decision == "APPROVED"
    assert decisions[0].decided_by_membership_id == context.reviewer_id
    assert decisions[0].comments == "Release approved after review."

    assert len(audit_events) == 2
    assert {event.action for event in audit_events} == {
        "DISPOSITION_APPROVED",
        "RELEASE_QUALITY_HOLD",
    }

    context.db.flush.assert_called_once()
    context.db.commit.assert_not_called()
    context.db.rollback.assert_not_called()


def test_rejection_returns_nonconformance_to_review_and_keeps_hold(
    monkeypatch,
):
    context = make_decision_context()
    authorize_reviewer(monkeypatch, context)

    result = service.decide_quality_disposition(
        context.db,
        organization_id=context.organization_id,
        disposition_id=context.disposition_id,
        reviewer_membership_id=context.reviewer_id,
        decision="REJECTED",
        comments="Insufficient evidence for release.",
    )

    assert result.decision == "REJECTED"
    assert result.disposition_status == "REJECTED"
    assert result.nonconformance_status == "UNDER_REVIEW"
    assert result.quality_hold_released is False

    assert context.disposition.status == "REJECTED"
    assert context.nonconformance.status == "UNDER_REVIEW"
    assert context.approval_request.status == "REJECTED"
    assert context.assignment.status == "COMPLETED"

    assert context.hold.status == "ACTIVE"
    assert context.hold.released_at is None
    assert context.hold.released_by_membership_id is None

    records = [call.args[0] for call in context.db.add.call_args_list]
    decisions = [r for r in records if isinstance(r, ApprovalDecision)]
    audit_events = [r for r in records if isinstance(r, AuditEvent)]

    assert len(decisions) == 1
    assert decisions[0].decision == "REJECTED"
    assert len(audit_events) == 1
    assert audit_events[0].action == "DISPOSITION_REJECTED"

    # No hold lookup is needed for rejection.
    assert context.db.scalar.call_count == 6
    context.db.commit.assert_not_called()
    context.db.rollback.assert_not_called()


@pytest.mark.parametrize("disposition_code", ["REWORK", "SCRAP", "HOLD"])
def test_approved_non_release_disposition_does_not_release_hold(
    monkeypatch,
    disposition_code,
):
    context = make_decision_context(disposition_code=disposition_code)
    authorize_reviewer(monkeypatch, context)

    result = service.decide_quality_disposition(
        context.db,
        organization_id=context.organization_id,
        disposition_id=context.disposition_id,
        reviewer_membership_id=context.reviewer_id,
        decision="APPROVED",
    )

    assert result.disposition_status == "APPROVED"
    assert result.nonconformance_status == "DISPOSITIONED"
    assert result.quality_hold_released is False

    assert context.hold.status == "ACTIVE"
    assert context.hold.released_at is None

    records = [call.args[0] for call in context.db.add.call_args_list]
    audit_events = [r for r in records if isinstance(r, AuditEvent)]

    assert len(audit_events) == 1
    assert audit_events[0].action == "DISPOSITION_APPROVED"

    # No active-hold lookup for a non-RELEASE disposition.
    assert context.db.scalar.call_count == 6


@pytest.mark.parametrize("decision", ["PENDING", "CANCELLED", "INVALID"])
def test_rejects_unsupported_decision_without_database_access(decision):
    db = Mock()

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="Decision must be APPROVED or REJECTED",
    ):
        service.decide_quality_disposition(
            db,
            organization_id=uuid4(),
            disposition_id=uuid4(),
            reviewer_membership_id=uuid4(),
            decision=decision,
        )

    db.scalar.assert_not_called()
    db.add.assert_not_called()


def test_rejects_comments_over_2000_characters_without_database_access():
    db = Mock()

    with pytest.raises(
        service.QualityDispositionConflictError,
        match="2000 characters",
    ):
        service.decide_quality_disposition(
            db,
            organization_id=uuid4(),
            disposition_id=uuid4(),
            reviewer_membership_id=uuid4(),
            decision="APPROVED",
            comments="x" * 2001,
        )

    db.scalar.assert_not_called()


def test_rejects_service_principal_as_reviewer(monkeypatch):
    context = make_decision_context()
    service_principal_reviewer = SimpleNamespace(
        id=context.reviewer_id,
        user_id=None,
        service_principal_id=uuid4(),
    )

    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: service_principal_reviewer,
    )

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="human reviewer",
    ):
        service.decide_quality_disposition(
            context.db,
            organization_id=context.organization_id,
            disposition_id=context.disposition_id,
            reviewer_membership_id=context.reviewer_id,
            decision="APPROVED",
        )

    context.db.add.assert_not_called()


def test_rechecks_reviewer_approval_permission(monkeypatch):
    context = make_decision_context()
    monkeypatch.setattr(
        service,
        "_require_active_membership",
        lambda *args, **kwargs: context.reviewer,
    )
    monkeypatch.setattr(
        service,
        "_has_permission",
        lambda *args, **kwargs: False,
    )

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="no longer has",
    ):
        service.decide_quality_disposition(
            context.db,
            organization_id=context.organization_id,
            disposition_id=context.disposition_id,
            reviewer_membership_id=context.reviewer_id,
            decision="APPROVED",
        )

    context.db.add.assert_not_called()
    context.db.commit.assert_not_called()


def test_rejects_self_approval(monkeypatch):
    context = make_decision_context()
    context.approval_request.requested_by_membership_id = context.reviewer_id

    with pytest.raises(
        service.QualityDispositionAuthorizationError,
        match="cannot approve their own",
    ):
        service.decide_quality_disposition(
            context.db,
            organization_id=context.organization_id,
            disposition_id=context.disposition_id,
            reviewer_membership_id=context.reviewer_id,
            decision="APPROVED",
        )

    context.db.add.assert_not_called()


def test_decision_service_never_commits_or_rolls_back(monkeypatch):
    context = make_decision_context(disposition_code="REWORK")
    authorize_reviewer(monkeypatch, context)

    service.decide_quality_disposition(
        context.db,
        organization_id=context.organization_id,
        disposition_id=context.disposition_id,
        reviewer_membership_id=context.reviewer_id,
        decision="APPROVED",
    )

    context.db.commit.assert_not_called()
    context.db.rollback.assert_not_called()
