from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.services.documents import (
    document_retrieval_governance_service as governance,
)


@pytest.fixture
def chunk_set():
    return SimpleNamespace(
        id=uuid4(),
        organization_id=uuid4(),
        facility_id=uuid4(),
        document_id=uuid4(),
        document_version_id=uuid4(),
        status="CHUNKED",
        chunk_count=3,
        embedding_status="EMBEDDED",
    )


@pytest.fixture
def identifiers(chunk_set):
    return {
        "organization_id": chunk_set.organization_id,
        "chunk_set_id": chunk_set.id,
        "membership_id": uuid4(),
    }


@pytest.fixture
def db(chunk_set):
    session = MagicMock()
    session.scalar.return_value = chunk_set
    return session


def authorize_human(monkeypatch):
    membership = SimpleNamespace(id=uuid4())

    monkeypatch.setattr(
        governance,
        "_require_authorized_human",
        lambda *args, **kwargs: membership,
    )
    return membership


def test_approval_appends_first_approval(
    db, chunk_set, identifiers, monkeypatch
):
    authorize_human(monkeypatch)
    monkeypatch.setattr(
        governance, "_require_source_eligibility", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(
        governance, "_get_latest_decision", lambda *args, **kwargs: None
    )

    result = governance.approve_document_retrieval(
        db, **identifiers
    )

    assert result.decision_type == "APPROVED"
    assert result.decision_sequence == 1
    assert result.organization_id == chunk_set.organization_id
    assert result.chunk_set_id == chunk_set.id
    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()


def test_approval_rejects_chunk_set_without_completed_embeddings(
    db, chunk_set, identifiers
):
    chunk_set.embedding_status = "PENDING"

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError,
        match="fully embedded",
    ):
        governance.approve_document_retrieval(db, **identifiers)

    db.flush.assert_not_called()


def test_approval_rejects_failed_embedding_set(
    db, chunk_set, identifiers
):
    chunk_set.embedding_status = "FAILED"

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError,
        match="fully embedded",
    ):
        governance.approve_document_retrieval(db, **identifiers)

    db.flush.assert_not_called()


def test_approval_rejects_non_chunked_set(
    db, chunk_set, identifiers, monkeypatch
):
    chunk_set.status = "PROCESSING"

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError
    ):
        governance.approve_document_retrieval(db, **identifiers)

    db.flush.assert_not_called()


def test_approval_rejects_empty_chunk_set(
    db, chunk_set, identifiers, monkeypatch
):
    chunk_set.chunk_count = 0

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError
    ):
        governance.approve_document_retrieval(db, **identifiers)

    db.flush.assert_not_called()


def test_approval_rejects_ineligible_source(
    db, chunk_set, identifiers, monkeypatch
):
    authorize_human(monkeypatch)

    def reject_source(*args, **kwargs):
        raise governance.DocumentRetrievalGovernanceConflictError(
            "Source is not eligible."
        )

    monkeypatch.setattr(
        governance, "_require_source_eligibility", reject_source
    )

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError
    ):
        governance.approve_document_retrieval(db, **identifiers)

    db.flush.assert_not_called()


def test_approval_rejects_already_approved_set(
    db, identifiers, monkeypatch
):
    authorize_human(monkeypatch)
    monkeypatch.setattr(
        governance, "_require_source_eligibility", lambda *args, **kwargs: None
    )
    approved = SimpleNamespace(
        decision_type="APPROVED",
        decision_sequence=1,
    )
    monkeypatch.setattr(
        governance, "_get_latest_decision", lambda *args, **kwargs: approved
    )

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError
    ):
        governance.approve_document_retrieval(db, **identifiers)

    db.flush.assert_not_called()


def test_reapproval_after_revocation_appends_next_sequence(
    db, identifiers, monkeypatch
):
    authorize_human(monkeypatch)
    monkeypatch.setattr(
        governance, "_require_source_eligibility", lambda *args, **kwargs: None
    )
    revoked = SimpleNamespace(
        decision_type="REVOKED",
        decision_sequence=2,
    )
    monkeypatch.setattr(
        governance,
        "_get_latest_decision",
        lambda *args, **kwargs: revoked,
    )

    result = governance.approve_document_retrieval(db, **identifiers)

    assert result.decision_type == "APPROVED"
    assert result.decision_sequence == 3


def test_revocation_appends_event_with_reason(
    db, identifiers, monkeypatch
):
    membership = authorize_human(monkeypatch)
    approved = SimpleNamespace(
        decision_type="APPROVED",
        decision_sequence=1,
    )
    monkeypatch.setattr(
        governance,
        "_get_latest_decision",
        lambda *args, **kwargs: approved,
    )

    result = governance.revoke_document_retrieval(
        db,
        **identifiers,
        reason="Quality document superseded.",
    )

    assert result.decision_type == "REVOKED"
    assert result.decision_sequence == 2
    assert result.reason == "Quality document superseded."
    assert result.decided_by_membership_id == membership.id
    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()


def test_revocation_requires_reason(db, identifiers):
    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError
    ):
        governance.revoke_document_retrieval(
            db,
            **identifiers,
            reason=" ",
        )

    db.flush.assert_not_called()


def test_revocation_rejects_missing_approval(
    db, identifiers, monkeypatch
):
    authorize_human(monkeypatch)
    monkeypatch.setattr(
        governance, "_get_latest_decision", lambda *args, **kwargs: None
    )

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError
    ):
        governance.revoke_document_retrieval(
            db,
            **identifiers,
            reason="Revocation test.",
        )

    db.flush.assert_not_called()


def test_revocation_rejects_already_revoked_set(
    db, identifiers, monkeypatch
):
    authorize_human(monkeypatch)
    revoked = SimpleNamespace(
        decision_type="REVOKED",
        decision_sequence=2,
    )
    monkeypatch.setattr(
        governance,
        "_get_latest_decision",
        lambda *args, **kwargs: revoked,
    )

    with pytest.raises(
        governance.DocumentRetrievalGovernanceConflictError
    ):
        governance.revoke_document_retrieval(
            db,
            **identifiers,
            reason="Already revoked.",
        )

    db.flush.assert_not_called()


def test_facility_scope_resolver_intersects_active_permission_assignments(monkeypatch):
    organization_id = uuid4()
    membership_id = uuid4()
    membership = SimpleNamespace(user_id=uuid4())
    user = SimpleNamespace(id=membership.user_id)
    shared_facility = uuid4()
    db = MagicMock()
    db.scalar.side_effect = [membership, user]
    db.scalars.side_effect = [
        SimpleNamespace(all=lambda: [shared_facility, uuid4()]),
        SimpleNamespace(all=lambda: [shared_facility]),
    ]

    scope = governance.resolve_authorized_facility_scope(
        db, organization_id=organization_id, membership_id=membership_id,
        permission_codes=("quality.inspections.read", "documents.rag.retrieve"),
    )

    assert scope == frozenset({shared_facility})


def test_facility_scope_resolver_rejects_missing_required_permission():
    db = MagicMock()
    membership = SimpleNamespace(user_id=uuid4())
    user = SimpleNamespace(id=membership.user_id)
    db.scalar.side_effect = [membership, user]
    db.scalars.return_value.all.return_value = []

    with pytest.raises(governance.DocumentRetrievalGovernanceAuthorizationError):
        governance.resolve_authorized_facility_scope(
            db, organization_id=uuid4(), membership_id=uuid4(),
            permission_codes=("quality.inspections.read",),
        )


def test_facility_scope_resolver_intersects_permissions_across_all_facilities():
    organization_id = uuid4()
    membership_id = uuid4()
    membership = SimpleNamespace(user_id=uuid4())
    user = SimpleNamespace(id=membership.user_id)
    facility_a, facility_b, facility_c, facility_d = (uuid4() for _ in range(4))
    db = MagicMock()
    db.scalar.side_effect = [membership, user]
    db.scalars.side_effect = [
        SimpleNamespace(all=lambda: [facility_a, facility_b, facility_c]),
        SimpleNamespace(all=lambda: [facility_b, facility_c, facility_d]),
        SimpleNamespace(all=lambda: [facility_b, facility_c]),
    ]

    scope = governance.resolve_authorized_facility_scope(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        permission_codes=(
            "quality.inspections.read",
            "documents.rag.retrieve",
            "documents.rag.approve",
        ),
    )

    assert scope == frozenset({facility_b, facility_c})


def test_facility_scope_resolver_treats_org_level_assignments_as_org_wide():
    organization_id = uuid4()
    membership_id = uuid4()
    membership = SimpleNamespace(user_id=uuid4())
    user = SimpleNamespace(id=membership.user_id)
    db = MagicMock()
    db.scalar.side_effect = [membership, user]
    db.scalars.side_effect = [
        SimpleNamespace(all=lambda: [None]),
        SimpleNamespace(all=lambda: [None]),
    ]

    scope = governance.resolve_authorized_facility_scope(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        permission_codes=(
            "quality.inspections.read",
            "documents.rag.retrieve",
        ),
    )

    assert scope is None


def test_facility_scope_resolver_keeps_org_documents_when_facility_intersection_is_empty():
    organization_id = uuid4()
    membership_id = uuid4()
    membership = SimpleNamespace(user_id=uuid4())
    user = SimpleNamespace(id=membership.user_id)
    facility_a, facility_b = uuid4(), uuid4()
    db = MagicMock()
    db.scalar.side_effect = [membership, user]
    db.scalars.side_effect = [
        SimpleNamespace(all=lambda: [facility_a]),
        SimpleNamespace(all=lambda: [facility_b]),
    ]

    scope = governance.resolve_authorized_facility_scope(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        permission_codes=(
            "quality.inspections.read",
            "documents.rag.retrieve",
        ),
    )

    assert scope == frozenset()

