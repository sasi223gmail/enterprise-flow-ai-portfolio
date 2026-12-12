"""Human approval and revocation of document RAG retrieval."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.permission_catalog import (
    DOCUMENTS_RAG_APPROVE,
    DOCUMENTS_RAG_REVOKE,
    get_permission_definition,
)
from enterprise_flow_ai_api.db.tenant_context import set_organization_context
from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_extraction import (
    DocumentExtraction,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import (
    DocumentVersion,
)
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.identity.role import Role
from enterprise_flow_ai_api.models.identity.role_permission import RolePermission
from enterprise_flow_ai_api.models.identity.user import User
from enterprise_flow_ai_api.models.identity.user_role_assignment import (
    UserRoleAssignment,
)


class DocumentRetrievalGovernanceError(ValueError):
    """Base error for retrieval governance operations."""


class DocumentRetrievalGovernanceNotFoundError(
    DocumentRetrievalGovernanceError
):
    """The tenant-scoped chunk set does not exist."""


class DocumentRetrievalGovernanceAuthorizationError(
    DocumentRetrievalGovernanceError
):
    """The actor is not authorized to make the requested decision."""


class DocumentRetrievalGovernanceConflictError(
    DocumentRetrievalGovernanceError
):
    """The requested approval or revocation is not a valid transition."""


def _get_locked_chunk_set(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
) -> DocumentChunkSet:
    """Resolve and lock the exact tenant-scoped chunk set."""
    chunk_set = db.scalar(
        select(DocumentChunkSet)
        .where(
            DocumentChunkSet.organization_id == organization_id,
            DocumentChunkSet.id == chunk_set_id,
        )
        .with_for_update()
    )

    if chunk_set is None:
        raise DocumentRetrievalGovernanceNotFoundError(
            "The document chunk set was not found."
        )

    return chunk_set


def _require_source_eligibility(
    db: Session,
    *,
    chunk_set: DocumentChunkSet,
) -> None:
    """Validate the exact active document, available version, and extraction."""
    eligible_version = db.scalar(
        select(DocumentVersion)
        .join(
            Document,
            (Document.organization_id == DocumentVersion.organization_id)
            & (Document.id == DocumentVersion.document_id),
        )
        .join(
            DocumentExtraction,
            (
                DocumentExtraction.organization_id
                == DocumentVersion.organization_id
            )
            & (
                DocumentExtraction.document_id
                == DocumentVersion.document_id
            )
            & (
                DocumentExtraction.document_version_id
                == DocumentVersion.id
            ),
        )
        .where(
            Document.organization_id == chunk_set.organization_id,
            Document.id == chunk_set.document_id,
            Document.status == "ACTIVE",
            DocumentVersion.organization_id == chunk_set.organization_id,
            DocumentVersion.document_id == chunk_set.document_id,
            DocumentVersion.id == chunk_set.document_version_id,
            DocumentVersion.status == "AVAILABLE",
            DocumentExtraction.organization_id == chunk_set.organization_id,
            DocumentExtraction.document_id == chunk_set.document_id,
            DocumentExtraction.document_version_id
            == chunk_set.document_version_id,
            DocumentExtraction.id == chunk_set.extraction_id,
            DocumentExtraction.status == "SUCCEEDED",
            Document.facility_id == chunk_set.facility_id,
        )
        .with_for_update()
    )

    if eligible_version is None:
        raise DocumentRetrievalGovernanceConflictError(
            "The source document, version, or extraction is no longer eligible."
        )


def _require_authorized_human(
    db: Session,
    *,
    organization_id: UUID,
    membership_id: UUID,
    permission_code: str,
    facility_id: UUID | None,
) -> OrganizationMembership:
    """Require an active human membership with the requested organization role."""
    if get_permission_definition(permission_code) is None:
        raise ValueError(
            f"Permission is not registered in the application catalogue: "
            f"{permission_code}"
        )

    membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.id == membership_id,
            OrganizationMembership.status == "ACTIVE",
            OrganizationMembership.user_id.is_not(None),
            OrganizationMembership.service_principal_id.is_(None),
        )
        .with_for_update()
    )

    if membership is None:
        raise DocumentRetrievalGovernanceAuthorizationError(
            "An active human organization membership is required."
        )

    user = db.scalar(
        select(User).where(
            User.id == membership.user_id,
            User.status == "ACTIVE",
        )
    )

    if user is None:
        raise DocumentRetrievalGovernanceAuthorizationError(
            "The human user associated with this membership is not active."
        )

    facility_scope = UserRoleAssignment.facility_id.is_(None)

    assignment_scope = (
        facility_scope
        if facility_id is None
        else or_(
            facility_scope,
            UserRoleAssignment.facility_id == facility_id,
        )
    )

    assignment_id = db.scalar(
        select(UserRoleAssignment.id)
        .join(
            Role,
            (Role.organization_id == UserRoleAssignment.organization_id)
            & (Role.id == UserRoleAssignment.role_id),
        )
        .join(
            RolePermission,
            (RolePermission.organization_id == Role.organization_id)
            & (RolePermission.role_id == Role.id),
        )
        .join(
            Permission,
            Permission.id == RolePermission.permission_id,
        )
        .where(
            UserRoleAssignment.organization_id == organization_id,
            UserRoleAssignment.membership_id == membership_id,
            UserRoleAssignment.status == "ACTIVE",
            assignment_scope,
            Role.status == "ACTIVE",
            Permission.code == permission_code,
            Permission.status == "ACTIVE",
        )
        .limit(1)
    )

    if assignment_id is None:
        raise DocumentRetrievalGovernanceAuthorizationError(
            f"The membership lacks {permission_code} permission."
        )

    return membership



def resolve_authorized_facility_scope(
    db: Session, *, organization_id: UUID, membership_id: UUID,
    permission_codes: tuple[str, ...],
) -> frozenset[UUID] | None:
    """Resolve intersecting active permission scopes; None means organization-wide.

    An empty set still permits organization-level documents, but no facility-
    level documents. Every requested permission must be actively assigned.
    """
    if not permission_codes:
        raise ValueError("At least one permission code is required.")
    membership = db.scalar(select(OrganizationMembership).where(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.id == membership_id,
        OrganizationMembership.status == "ACTIVE",
        OrganizationMembership.user_id.is_not(None),
        OrganizationMembership.service_principal_id.is_(None),
    ))
    if membership is None:
        raise DocumentRetrievalGovernanceAuthorizationError(
            "An active human organization membership is required."
        )
    user = db.scalar(select(User).where(
        User.id == membership.user_id, User.status == "ACTIVE"
    ))
    if user is None:
        raise DocumentRetrievalGovernanceAuthorizationError(
            "The human user associated with this membership is not active."
        )
    effective: frozenset[UUID] | None = None
    for code in permission_codes:
        if get_permission_definition(code) is None:
            raise ValueError(f"Permission is not registered: {code}")
        facilities = db.scalars(
            select(UserRoleAssignment.facility_id)
            .join(Role, (Role.organization_id == UserRoleAssignment.organization_id)
                   & (Role.id == UserRoleAssignment.role_id))
            .join(RolePermission, (RolePermission.organization_id == Role.organization_id)
                   & (RolePermission.role_id == Role.id))
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(
                UserRoleAssignment.organization_id == organization_id,
                UserRoleAssignment.membership_id == membership_id,
                UserRoleAssignment.status == "ACTIVE",
                Role.status == "ACTIVE", Permission.code == code,
                Permission.status == "ACTIVE",
            ).distinct()
        ).all()
        if not facilities:
            raise DocumentRetrievalGovernanceAuthorizationError(
                f"The membership lacks {code} permission."
            )
        if None not in facilities:
            scope = frozenset(facilities)
            effective = scope if effective is None else effective.intersection(scope)
    return effective


def _get_latest_decision(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
) -> DocumentRetrievalDecision | None:
    """Return the latest append-only decision for this chunk set."""
    return db.scalar(
        select(DocumentRetrievalDecision)
        .where(
            DocumentRetrievalDecision.organization_id == organization_id,
            DocumentRetrievalDecision.chunk_set_id == chunk_set_id,
        )
        .order_by(desc(DocumentRetrievalDecision.decision_sequence))
        .limit(1)
    )


def _append_decision(
    db: Session,
    *,
    chunk_set: DocumentChunkSet,
    membership_id: UUID,
    decision_type: str,
    reason: str | None,
) -> DocumentRetrievalDecision:
    """Append the next decision while the parent chunk-set row is locked."""
    latest = _get_latest_decision(
        db,
        organization_id=chunk_set.organization_id,
        chunk_set_id=chunk_set.id,
    )

    decision = DocumentRetrievalDecision(
        organization_id=chunk_set.organization_id,
        document_id=chunk_set.document_id,
        document_version_id=chunk_set.document_version_id,
        chunk_set_id=chunk_set.id,
        decision_sequence=(
            1 if latest is None else latest.decision_sequence + 1
        ),
        decision_type=decision_type,
        decided_by_membership_id=membership_id,
        reason=reason,
    )

    db.add(decision)
    db.flush()
    return decision


def approve_document_retrieval(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
    membership_id: UUID,
    reason: str | None = None,
) -> DocumentRetrievalDecision:
    """Approve an eligible chunk set for retrieval."""
    set_organization_context(db, organization_id)
    chunk_set = _get_locked_chunk_set(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    if chunk_set.status != "CHUNKED" or chunk_set.chunk_count <= 0:
        raise DocumentRetrievalGovernanceConflictError(
            "Only a completed chunk set with persisted chunks can be approved."
        )
    if chunk_set.embedding_status != "EMBEDDED":
        raise DocumentRetrievalGovernanceConflictError(
            "Only a fully embedded chunk set can be approved for retrieval."
        )

    _require_source_eligibility(db, chunk_set=chunk_set)

    membership = _require_authorized_human(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        permission_code=DOCUMENTS_RAG_APPROVE.code,
        facility_id=chunk_set.facility_id,
    )

    latest = _get_latest_decision(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    if latest is not None and latest.decision_type == "APPROVED":
        raise DocumentRetrievalGovernanceConflictError(
            "This chunk set is already approved for retrieval."
        )

    return _append_decision(
        db,
        chunk_set=chunk_set,
        membership_id=membership.id,
        decision_type="APPROVED",
        reason=reason,
    )


def revoke_document_retrieval(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
    membership_id: UUID,
    reason: str,
) -> DocumentRetrievalDecision:
    """Revoke a current approval without changing its historical event."""
    if not reason or not reason.strip():
        raise DocumentRetrievalGovernanceConflictError(
            "A non-empty reason is required to revoke retrieval approval."
        )

    set_organization_context(db, organization_id)
    chunk_set = _get_locked_chunk_set(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    membership = _require_authorized_human(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        permission_code=DOCUMENTS_RAG_REVOKE.code,
        facility_id=chunk_set.facility_id,
    )

    latest = _get_latest_decision(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    if latest is None or latest.decision_type != "APPROVED":
        raise DocumentRetrievalGovernanceConflictError(
            "Only a currently approved chunk set can be revoked."
        )

    return _append_decision(
        db,
        chunk_set=chunk_set,
        membership_id=membership.id,
        decision_type="REVOKED",
        reason=reason.strip(),
    )
