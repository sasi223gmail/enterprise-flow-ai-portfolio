"""PostgreSQL integration tests for real RAG retrieval authorization."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.permission_catalog import (
    DOCUMENTS_RAG_APPROVE,
    DOCUMENTS_RAG_RETRIEVE,
    DOCUMENTS_RAG_REVOKE,
)
from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_extraction import (
    DocumentExtraction,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import DocumentVersion
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.service_principal import ServicePrincipal
from enterprise_flow_ai_api.models.identity.user import User
from enterprise_flow_ai_api.models.identity.user_role_assignment import (
    UserRoleAssignment,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.documents.document_retrieval_governance_service import (
    DocumentRetrievalGovernanceAuthorizationError,
    _require_authorized_human,
    approve_document_retrieval,
    revoke_document_retrieval,
)
from enterprise_flow_ai_api.services.documents.document_retrieval_service import (
    retrieve_approved_document_chunks,
)


def create_authorization_graph(
    db_session: Session,
    *,
    assignment_facility_id=None,
) -> tuple[OrganizationMembership, Facility, Facility]:
    """Create an isolated organization, human membership, and retrieval grant."""
    organization = Organization(
        code=f"RAG-AUTH-{uuid4().hex[:16]}",
        name="RAG Authorization Integration Test",
        status="ACTIVE",
    )
    db_session.add(organization)
    db_session.flush()

    assigned_facility = Facility(
        organization_id=organization.id,
        code="RAG-A",
        name="RAG Authorization Facility A",
        status="ACTIVE",
    )
    other_facility = Facility(
        organization_id=organization.id,
        code="RAG-B",
        name="RAG Authorization Facility B",
        status="ACTIVE",
    )
    user = User(
        email=f"{uuid4().hex}@example.invalid",
        display_name="RAG Authorization Tester",
        status="ACTIVE",
    )
    db_session.add_all([assigned_facility, other_facility, user])
    db_session.flush()

    membership = OrganizationMembership(
        organization_id=organization.id,
        user_id=user.id,
        service_principal_id=None,
        status="ACTIVE",
    )
    role = Role(
        organization_id=organization.id,
        code=f"RAG_READER_{uuid4().hex[:12]}",
        name="RAG Reader",
        status="ACTIVE",
    )
    permissions = (
        DOCUMENTS_RAG_RETRIEVE,
        DOCUMENTS_RAG_APPROVE,
        DOCUMENTS_RAG_REVOKE,
    )
    permission_records = []
    for definition in permissions:
        permission = db_session.scalar(
            select(Permission).where(Permission.code == definition.code)
        )
        if permission is None:
            permission = Permission(
                code=definition.code,
                name=definition.name,
                description=definition.description,
                status="ACTIVE",
            )
            db_session.add(permission)
        elif permission.status != "ACTIVE":
            permission.status = "ACTIVE"
        permission_records.append(permission)

    db_session.add_all([membership, role])
    db_session.flush()

    db_session.add_all(
        [
            *[
                RolePermission(
                    organization_id=organization.id,
                    role_id=role.id,
                    permission_id=permission.id,
                )
                for permission in permission_records
            ],
            UserRoleAssignment(
                organization_id=organization.id,
                membership_id=membership.id,
                role_id=role.id,
                facility_id=assignment_facility_id,
                status="ACTIVE",
            ),
        ]
    )
    db_session.flush()

    return membership, assigned_facility, other_facility


def test_postgres_retrieval_authorization_allows_matching_facility(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )
    # The fixture's assignment is organization-wide by default; replace it
    # with an exact facility grant to exercise facility matching.
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = assigned_facility.id
    db_session.flush()

    result = _require_authorized_human(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        permission_code=DOCUMENTS_RAG_RETRIEVE.code,
        facility_id=assigned_facility.id,
    )

    assert result.id == membership.id


def test_postgres_retrieval_authorization_rejects_other_facility(
    db_session: Session,
) -> None:
    membership, assigned_facility, other_facility = create_authorization_graph(
        db_session,
    )
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = assigned_facility.id
    db_session.flush()

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=membership.organization_id,
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=other_facility.id,
        )


def test_postgres_retrieval_authorization_allows_org_wide_grant(
    db_session: Session,
) -> None:
    membership, _assigned_facility, other_facility = create_authorization_graph(
        db_session,
    )

    result = _require_authorized_human(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        permission_code=DOCUMENTS_RAG_RETRIEVE.code,
        facility_id=other_facility.id,
    )

    assert result.id == membership.id


def test_postgres_retrieval_authorization_rejects_wrong_organization(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=uuid4(),
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=assigned_facility.id,
        )


def test_postgres_retrieval_authorization_rejects_unknown_permission(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )

    with pytest.raises(ValueError, match="not registered"):
        _require_authorized_human(
            db_session,
            organization_id=membership.organization_id,
            membership_id=membership.id,
            permission_code="documents.rag.unknown",
            facility_id=assigned_facility.id,
        )


def test_postgres_retrieval_authorization_rejects_inactive_membership(
    db_session: Session,
) -> None:
    membership, assigned_facility, _other_facility = create_authorization_graph(
        db_session,
    )
    membership.status = "INACTIVE"
    db_session.flush()

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=membership.organization_id,
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=assigned_facility.id,
        )


def test_postgres_retrieval_authorization_rejects_service_principal(
    db_session: Session,
) -> None:
    organization = Organization(
        code=f"RAG-SP-{uuid4().hex[:16]}",
        name="RAG Service Principal Authorization Test",
        status="ACTIVE",
    )
    db_session.add(organization)
    db_session.flush()

    facility = Facility(
        organization_id=organization.id,
        code="RAG-SP",
        name="RAG Service Principal Facility",
        status="ACTIVE",
    )
    service_principal = ServicePrincipal(
        code=f"RAG-SP-{uuid4().hex[:12]}",
        name="RAG Service Principal",
        status="ACTIVE",
    )
    db_session.add_all([facility, service_principal])
    db_session.flush()

    membership = OrganizationMembership(
        organization_id=organization.id,
        user_id=None,
        service_principal_id=service_principal.id,
        status="ACTIVE",
    )
    db_session.add(membership)
    db_session.flush()

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        _require_authorized_human(
            db_session,
            organization_id=organization.id,
            membership_id=membership.id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=facility.id,
        )

def create_embedded_document_graph(
    db_session: Session,
    *,
    organization_id,
    facility_id,
    membership_id,
) -> tuple[DocumentChunkSet, DocumentChunk]:
    """Persist a complete synthetic source graph with a real pgvector value."""
    now = datetime.now(UTC)
    content = (
        "Synthetic MQT quality specification. Moisture must be between "
        "0.0 and 2.5 percent inclusive."
    )
    fingerprint = sha256(content.encode("utf-8")).hexdigest()
    document = Document(
        organization_id=organization_id,
        facility_id=facility_id,
        document_type="QUALITY_SPECIFICATION",
        title="PostgreSQL RAG lifecycle integration specification",
        description="Synthetic integration-test source.",
        source_system="POSTGRES_RAG_INTEGRATION_TEST",
        external_reference=f"RAG-INT-{uuid4()}",
        status="ACTIVE",
        created_by_membership_id=membership_id,
    )
    db_session.add(document)
    db_session.flush()

    version = DocumentVersion(
        organization_id=organization_id,
        document_id=document.id,
        version_number=1,
        storage_provider="synthetic",
        storage_key=f"integration/{document.id}/v1.txt",
        original_filename="integration-spec.txt",
        media_type="text/plain",
        size_bytes=len(content.encode("utf-8")),
        sha256=fingerprint,
        status="AVAILABLE",
        uploaded_by_membership_id=membership_id,
        status_changed_at=now,
    )
    db_session.add(version)
    db_session.flush()

    extraction = DocumentExtraction(
        organization_id=organization_id,
        document_id=document.id,
        document_version_id=version.id,
        extraction_profile="SYNTHETIC_TEST_V1",
        attempt_number=1,
        idempotency_key=f"rag-integration:{document.id}:extract",
        request_fingerprint=fingerprint,
        status="SUCCEEDED",
        claim_generation=0,
        requested_by_membership_id=membership_id,
        provider="synthetic",
        model_name="integration-fixture",
        result_data={"text": content},
        validation_data={"accepted": True},
        started_at=now,
        completed_at=now,
        status_changed_at=now,
    )
    db_session.add(extraction)
    db_session.flush()

    chunk_set = DocumentChunkSet(
        organization_id=organization_id,
        document_id=document.id,
        facility_id=facility_id,
        document_version_id=version.id,
        extraction_id=extraction.id,
        scope_code="MQT_QUALITY",
        status="CHUNKED",
        chunking_strategy="INTEGRATION_TEST",
        chunking_version="1.0",
        embedding_provider="synthetic",
        embedding_model="integration-vector",
        embedding_dimensions=768,
        embedding_task_type="RETRIEVAL_DOCUMENT",
        embedding_status="EMBEDDED",
        embedding_started_at=now,
        embedding_completed_at=now,
        embedding_attempt_count=1,
        chunk_count=1,
        idempotency_key=f"rag-integration:{document.id}:chunks",
        request_fingerprint=fingerprint,
        completed_at=now,
    )
    db_session.add(chunk_set)
    db_session.flush()

    vector = [1.0] + [0.0] * 767
    chunk = DocumentChunk(
        organization_id=organization_id,
        chunk_set_id=chunk_set.id,
        chunk_ordinal=0,
        content=content,
        content_sha256=fingerprint,
        page_start=2,
        page_end=2,
        section_path="4.2 Acceptance criteria",
        source_metadata={"synthetic": True},
        embedding=vector,
    )
    db_session.add(chunk)
    db_session.flush()
    return chunk_set, chunk


def test_postgres_retrieval_requires_approval_and_stops_after_revocation(
    db_session: Session,
) -> None:
    membership, facility, _other_facility = create_authorization_graph(
        db_session,
    )
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = facility.id

    chunk_set, chunk = create_embedded_document_graph(
        db_session,
        organization_id=membership.organization_id,
        facility_id=facility.id,
        membership_id=membership.id,
    )

    query_vector = [1.0] + [0.0] * 767
    before_approval = retrieve_approved_document_chunks(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        facility_id=facility.id,
        query_embedding=query_vector,
    )
    assert before_approval == []

    approval = approve_document_retrieval(
        db_session,
        organization_id=membership.organization_id,
        chunk_set_id=chunk_set.id,
        membership_id=membership.id,
        reason="Approved by integration-test governor.",
    )
    assert approval.decision_type == "APPROVED"

    after_approval = retrieve_approved_document_chunks(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        facility_id=facility.id,
        query_embedding=query_vector,
    )
    assert [item.chunk.id for item in after_approval] == [chunk.id]
    assert after_approval[0].document_title == "PostgreSQL RAG lifecycle integration specification"
    assert after_approval[0].chunk.page_start == 2
    assert after_approval[0].chunk.section_path == "4.2 Acceptance criteria"

    revocation = revoke_document_retrieval(
        db_session,
        organization_id=membership.organization_id,
        chunk_set_id=chunk_set.id,
        membership_id=membership.id,
        reason="Integration test verifies immediate revocation.",
    )
    assert revocation.decision_type == "REVOKED"

    after_revocation = retrieve_approved_document_chunks(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        facility_id=facility.id,
        query_embedding=query_vector,
    )
    assert after_revocation == []

    reapproval = approve_document_retrieval(
        db_session,
        organization_id=membership.organization_id,
        chunk_set_id=chunk_set.id,
        membership_id=membership.id,
        reason="Integration test verifies restoration after revocation.",
    )
    assert reapproval.decision_type == "APPROVED"
    assert reapproval.decision_sequence == 3

    after_reapproval = retrieve_approved_document_chunks(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        facility_id=facility.id,
        query_embedding=query_vector,
    )
    assert [item.chunk.id for item in after_reapproval] == [chunk.id]

    decisions = db_session.scalars(
        select(DocumentRetrievalDecision)
        .where(
            DocumentRetrievalDecision.organization_id == membership.organization_id,
            DocumentRetrievalDecision.chunk_set_id == chunk_set.id,
        )
        .order_by(DocumentRetrievalDecision.decision_sequence)
    ).all()
    assert [decision.decision_type for decision in decisions] == [
        "APPROVED",
        "REVOKED",
        "APPROVED",
    ]
    assert [decision.decision_sequence for decision in decisions] == [1, 2, 3]

def test_postgres_retrieval_excludes_approved_superseded_version(
    db_session: Session,
) -> None:
    membership, facility, _other_facility = create_authorization_graph(
        db_session,
    )
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = facility.id

    revision_one, _chunk_one = create_embedded_document_graph(
        db_session,
        organization_id=membership.organization_id,
        facility_id=facility.id,
        membership_id=membership.id,
    )
    document = db_session.get(Document, revision_one.document_id)
    now = datetime.now(UTC)
    revision_two_content = (
        "Synthetic specification revision 2 supersedes revision 1. "
        "The current moisture maximum is 2.3 percent."
    )
    fingerprint = sha256(revision_two_content.encode("utf-8")).hexdigest()
    version_two = DocumentVersion(
        organization_id=membership.organization_id,
        document_id=document.id,
        version_number=2,
        storage_provider="synthetic",
        storage_key=f"integration/{document.id}/v2.txt",
        original_filename="integration-spec-v2.txt",
        media_type="text/plain",
        size_bytes=len(revision_two_content.encode("utf-8")),
        sha256=fingerprint,
        status="AVAILABLE",
        uploaded_by_membership_id=membership.id,
        status_changed_at=now,
    )
    db_session.add(version_two)
    db_session.flush()

    extraction_two = DocumentExtraction(
        organization_id=membership.organization_id,
        document_id=document.id,
        document_version_id=version_two.id,
        extraction_profile="SYNTHETIC_TEST_V1",
        attempt_number=1,
        idempotency_key=f"rag-integration:{document.id}:extract:v2",
        request_fingerprint=fingerprint,
        status="SUCCEEDED",
        claim_generation=0,
        requested_by_membership_id=membership.id,
        provider="synthetic",
        model_name="integration-fixture",
        result_data={"text": revision_two_content},
        validation_data={"accepted": True},
        started_at=now,
        completed_at=now,
        status_changed_at=now,
    )
    db_session.add(extraction_two)
    db_session.flush()

    revision_two = DocumentChunkSet(
        organization_id=membership.organization_id,
        document_id=document.id,
        facility_id=facility.id,
        document_version_id=version_two.id,
        extraction_id=extraction_two.id,
        scope_code="MQT_QUALITY",
        status="CHUNKED",
        chunking_strategy="INTEGRATION_TEST",
        chunking_version="1.0",
        embedding_provider="synthetic",
        embedding_model="integration-vector",
        embedding_dimensions=768,
        embedding_task_type="RETRIEVAL_DOCUMENT",
        embedding_status="EMBEDDED",
        embedding_started_at=now,
        embedding_completed_at=now,
        embedding_attempt_count=1,
        chunk_count=1,
        idempotency_key=f"rag-integration:{document.id}:chunks:v2",
        request_fingerprint=fingerprint,
        completed_at=now,
    )
    db_session.add(revision_two)
    db_session.flush()
    db_session.add(
        DocumentChunk(
            organization_id=membership.organization_id,
            chunk_set_id=revision_two.id,
            chunk_ordinal=0,
            content=revision_two_content,
            content_sha256=fingerprint,
            page_start=4,
            page_end=4,
            section_path="4.2 Acceptance criteria — Revision 2",
            source_metadata={"synthetic": True, "revision": 2},
            embedding=[1.0] + [0.0] * 767,
        )
    )
    db_session.flush()

    for chunk_set in (revision_one, revision_two):
        approve_document_retrieval(
            db_session,
            organization_id=membership.organization_id,
            chunk_set_id=chunk_set.id,
            membership_id=membership.id,
            reason="Integration test version lifecycle approval.",
        )

    retrieved = retrieve_approved_document_chunks(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        facility_id=facility.id,
        query_embedding=[1.0] + [0.0] * 767,
    )

    assert len(retrieved) == 1
    assert retrieved[0].chunk.chunk_set_id == revision_two.id
    assert retrieved[0].document_version_number == 2
    assert "revision 2" in retrieved[0].chunk.content


@pytest.mark.parametrize(
    ("ineligible_state", "expected"),
    [
        ("extraction_failed", "extraction"),
        ("chunk_set_pending", "chunk_set"),
        ("chunk_set_failed", "chunk_set"),
        ("embedding_pending", "embedding"),
        ("embedding_failed", "embedding"),
        ("chunk_embedding_missing", "chunk_embedding"),
    ],
)
def test_postgres_retrieval_excludes_incomplete_or_failed_sources(
    db_session: Session,
    ineligible_state: str,
    expected: str,
) -> None:
    """Never retrieve a source unless extraction, chunking, and embeddings completed."""
    membership, facility, _other_facility = create_authorization_graph(
        db_session,
    )
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = facility.id

    chunk_set, chunk = create_embedded_document_graph(
        db_session,
        organization_id=membership.organization_id,
        facility_id=facility.id,
        membership_id=membership.id,
    )

    if expected == "extraction":
        extraction = db_session.get(DocumentExtraction, chunk_set.extraction_id)
        extraction.status = "FAILED"
    elif expected == "chunk_set":
        chunk_set.status = "PENDING" if ineligible_state.endswith("pending") else "FAILED"
    elif expected == "embedding":
        chunk_set.embedding_status = (
            "PENDING" if ineligible_state.endswith("pending") else "FAILED"
        )
        if chunk_set.embedding_status == "FAILED":
            chunk_set.embedding_error_code = "SYNTHETIC_EMBEDDING_FAILURE"
    elif expected == "chunk_embedding":
        chunk.embedding = None

    # Seed the governance decision directly so this test isolates retrieval
    # eligibility rather than approval-service validation.
    db_session.add(
        DocumentRetrievalDecision(
            organization_id=membership.organization_id,
            document_id=chunk_set.document_id,
            document_version_id=chunk_set.document_version_id,
            chunk_set_id=chunk_set.id,
            decision_sequence=1,
            decision_type="APPROVED",
            decided_by_membership_id=membership.id,
            reason="Synthetic integration-test approval.",
        )
    )
    db_session.flush()

    retrieved = retrieve_approved_document_chunks(
        db_session,
        organization_id=membership.organization_id,
        membership_id=membership.id,
        facility_id=facility.id,
        query_embedding=[1.0] + [0.0] * 767,
    )

    assert retrieved == [], (
        f"Retrieval returned an ineligible source for state {ineligible_state}."
    )


def test_postgres_governance_history_preserves_prior_approval_after_revocation(
    db_session: Session,
) -> None:
    """Revocation appends a new event and preserves the original approval event."""
    membership, facility, _other_facility = create_authorization_graph(
        db_session,
    )
    assignment = db_session.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.organization_id == membership.organization_id,
            UserRoleAssignment.membership_id == membership.id,
        )
    )
    assignment.facility_id = facility.id

    chunk_set, _chunk = create_embedded_document_graph(
        db_session,
        organization_id=membership.organization_id,
        facility_id=facility.id,
        membership_id=membership.id,
    )
    approval = approve_document_retrieval(
        db_session,
        organization_id=membership.organization_id,
        chunk_set_id=chunk_set.id,
        membership_id=membership.id,
        reason="Original approval retained for audit.",
    )
    approval_snapshot = (
        approval.id,
        approval.decision_sequence,
        approval.decision_type,
        approval.reason,
        approval.decided_by_membership_id,
        approval.decided_at,
    )

    revocation = revoke_document_retrieval(
        db_session,
        organization_id=membership.organization_id,
        chunk_set_id=chunk_set.id,
        membership_id=membership.id,
        reason="Superseded by a newer controlled document.",
    )
    db_session.flush()
    db_session.refresh(approval)

    assert (
        approval.id,
        approval.decision_sequence,
        approval.decision_type,
        approval.reason,
        approval.decided_by_membership_id,
        approval.decided_at,
    ) == approval_snapshot
    assert revocation.decision_sequence == approval.decision_sequence + 1
    assert revocation.decision_type == "REVOKED"

    history = db_session.scalars(
        select(DocumentRetrievalDecision)
        .where(
            DocumentRetrievalDecision.organization_id == membership.organization_id,
            DocumentRetrievalDecision.chunk_set_id == chunk_set.id,
        )
        .order_by(DocumentRetrievalDecision.decision_sequence)
    ).all()
    assert [event.decision_type for event in history] == ["APPROVED", "REVOKED"]
    assert [event.decision_sequence for event in history] == [1, 2]

def test_postgres_retrieval_isolates_two_organizations(
    db_session: Session,
) -> None:
    """The real PostgreSQL retrieval query returns only the caller's tenant rows."""
    first_membership, first_facility, _ = create_authorization_graph(db_session)
    second_membership, second_facility, _ = create_authorization_graph(db_session)

    for membership, facility in (
        (first_membership, first_facility),
        (second_membership, second_facility),
    ):
        assignment = db_session.scalar(
            select(UserRoleAssignment).where(
                UserRoleAssignment.organization_id == membership.organization_id,
                UserRoleAssignment.membership_id == membership.id,
            )
        )
        assignment.facility_id = facility.id

    first_set, first_chunk = create_embedded_document_graph(
        db_session,
        organization_id=first_membership.organization_id,
        facility_id=first_facility.id,
        membership_id=first_membership.id,
    )
    second_set, second_chunk = create_embedded_document_graph(
        db_session,
        organization_id=second_membership.organization_id,
        facility_id=second_facility.id,
        membership_id=second_membership.id,
    )
    for membership, chunk_set in (
        (first_membership, first_set),
        (second_membership, second_set),
    ):
        approve_document_retrieval(
            db_session,
            organization_id=membership.organization_id,
            chunk_set_id=chunk_set.id,
            membership_id=membership.id,
            reason="Approve isolated tenant integration fixture.",
        )

    query_vector = [1.0] + [0.0] * 767
    first_results = retrieve_approved_document_chunks(
        db_session,
        organization_id=first_membership.organization_id,
        membership_id=first_membership.id,
        facility_id=first_facility.id,
        query_embedding=query_vector,
    )
    second_results = retrieve_approved_document_chunks(
        db_session,
        organization_id=second_membership.organization_id,
        membership_id=second_membership.id,
        facility_id=second_facility.id,
        query_embedding=query_vector,
    )

    assert [item.chunk.id for item in first_results] == [first_chunk.id]
    assert [item.chunk.id for item in second_results] == [second_chunk.id]


def test_postgres_retrieval_rejects_membership_from_another_organization(
    db_session: Session,
) -> None:
    """A valid human membership cannot be replayed against another tenant."""
    first_membership, first_facility, _ = create_authorization_graph(db_session)
    second_membership, _second_facility, _ = create_authorization_graph(db_session)

    with pytest.raises(DocumentRetrievalGovernanceAuthorizationError):
        retrieve_approved_document_chunks(
            db_session,
            organization_id=first_membership.organization_id,
            membership_id=second_membership.id,
            facility_id=first_facility.id,
            query_embedding=[1.0] + [0.0] * 767,
        )


@pytest.mark.parametrize(
    "mutation_sql",
    [
        "UPDATE documents.document_retrieval_decisions SET reason = 'tampered' WHERE id = :id",
        "DELETE FROM documents.document_retrieval_decisions WHERE id = :id",
    ],
)
def test_postgres_retrieval_decisions_are_database_append_only(
    db_session: Session,
    mutation_sql: str,
) -> None:
    """A database trigger rejects mutation even for a table-owning test role."""
    membership, facility, _other_facility = create_authorization_graph(
        db_session,
    )
    chunk_set, _chunk = create_embedded_document_graph(
        db_session,
        organization_id=membership.organization_id,
        facility_id=facility.id,
        membership_id=membership.id,
    )
    decision = approve_document_retrieval(
        db_session,
        organization_id=membership.organization_id,
        chunk_set_id=chunk_set.id,
        membership_id=membership.id,
        reason="Append-only trigger integration test.",
    )

    with pytest.raises(DBAPIError, match="append-only"):
        db_session.execute(
            text(mutation_sql),
            {"id": decision.id},
        )
