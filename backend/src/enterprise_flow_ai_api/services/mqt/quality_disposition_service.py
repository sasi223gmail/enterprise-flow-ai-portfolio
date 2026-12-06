"""Application service for proposing quality dispositions."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.audit.audit_event import AuditEvent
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
from enterprise_flow_ai_api.models.mqt import (
    Nonconformance,
    ProductionBatchReference,
    QualityDisposition,
    QualityHold,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.models.workflow.approval_assignment import (
    ApprovalAssignment,
)
from enterprise_flow_ai_api.models.workflow.approval_decision import (
    ApprovalDecision,
)
from enterprise_flow_ai_api.models.workflow.approval_policy import ApprovalPolicy
from enterprise_flow_ai_api.models.workflow.approval_policy_version import (
    ApprovalPolicyVersion,
)
from enterprise_flow_ai_api.models.workflow.approval_request import ApprovalRequest

APPROVAL_POLICY_CODE = "QUALITY_DISPOSITION"

PROPOSER_PERMISSION = "quality.dispositions.propose"
APPROVER_PERMISSION = "quality.dispositions.approve"

AUTOUSER_CODE = "AUTOUSER"

VALID_DISPOSITIONS = frozenset(
    {
        "RELEASE",
        "REWORK",
        "SCRAP",
        "RETURN_TO_SUPPLIER",
        "HOLD",
    }
)


class QualityDispositionError(ValueError):
    """Base exception for quality disposition application errors."""


class QualityDispositionNotFoundError(QualityDispositionError):
    """Raised when a requested nonconformance does not exist."""


class QualityDispositionConflictError(QualityDispositionError):
    """Raised when a disposition cannot be proposed in the current state."""


class QualityDispositionAuthorizationError(QualityDispositionError):
    """Raised when a proposer or reviewer lacks required authorization."""


@dataclass(frozen=True, slots=True)
class QualityDispositionProposalResult:
    """Identifiers created by a successful disposition proposal."""

    organization_id: UUID
    disposition_id: UUID
    approval_request_id: UUID
    approval_assignment_id: UUID
    reviewer_membership_id: UUID


def _require_active_membership(
    db: Session,
    *,
    organization_id: UUID,
    membership_id: UUID,
) -> OrganizationMembership:
    membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "ACTIVE",
        )
        .with_for_update()
    )

    if membership is None:
        raise QualityDispositionAuthorizationError(
            "An active organization membership is required."
        )

    return membership


def _has_permission(
    db: Session,
    *,
    organization_id: UUID,
    membership_id: UUID,
    permission_code: str,
    facility_id: UUID | None,
) -> bool:
    scope_condition = (
        UserRoleAssignment.facility_id.is_(None)
        if facility_id is None
        else or_(
            UserRoleAssignment.facility_id.is_(None),
            UserRoleAssignment.facility_id == facility_id,
        )
    )

    statement = (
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
            scope_condition,
            Role.status == "ACTIVE",
            Permission.code == permission_code,
            Permission.status == "ACTIVE",
        )
        .limit(1)
    )

    return db.scalar(statement) is not None


def _validate_proposer(
    db: Session,
    *,
    organization_id: UUID,
    membership: OrganizationMembership,
    facility_id: UUID | None,
) -> None:
    if membership.service_principal_id is not None:
        service_principal = db.scalar(
            select(ServicePrincipal).where(
                ServicePrincipal.id == membership.service_principal_id,
                ServicePrincipal.code == AUTOUSER_CODE,
                ServicePrincipal.status == "ACTIVE",
            )
        )

        if service_principal is None:
            raise QualityDispositionAuthorizationError(
                "Only the active AutoUser service principal may propose "
                "as a non-human identity."
            )
    else:
        user = db.get(User, membership.user_id)

        if user is None or user.status != "ACTIVE":
            raise QualityDispositionAuthorizationError(
                "The proposing human user must be active."
            )

    if not _has_permission(
        db,
        organization_id=organization_id,
        membership_id=membership.id,
        permission_code=PROPOSER_PERMISSION,
        facility_id=facility_id,
    ):
        raise QualityDispositionAuthorizationError(
            "The proposer lacks quality.dispositions.propose permission."
        )


def _resolve_reviewer(
    db: Session,
    *,
    organization_id: UUID,
    policy_version: ApprovalPolicyVersion,
    proposer_membership_id: UUID,
    facility_id: UUID | None,
) -> OrganizationMembership:
    policy_data = policy_version.policy_data

    if not isinstance(policy_data, dict):
        raise QualityDispositionConflictError(
            "The published approval policy must contain an object."
        )

    reviewer_value = policy_data.get("reviewer_membership_id")

    try:
        reviewer_id = UUID(str(reviewer_value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise QualityDispositionConflictError(
            "The published approval policy must contain a valid "
            "reviewer_membership_id UUID."
        ) from exc

    if reviewer_id == proposer_membership_id:
        raise QualityDispositionConflictError(
            "The proposer cannot approve their own disposition."
        )

    reviewer = _require_active_membership(
        db,
        organization_id=organization_id,
        membership_id=reviewer_id,
    )

    if reviewer.user_id is None or reviewer.service_principal_id is not None:
        raise QualityDispositionAuthorizationError(
            "The disposition reviewer must be a human organization member."
        )

    reviewer_user = db.get(User, reviewer.user_id)

    if reviewer_user is None or reviewer_user.status != "ACTIVE":
        raise QualityDispositionAuthorizationError(
            "The disposition reviewer must have an active human user account."
        )

    if not _has_permission(
        db,
        organization_id=organization_id,
        membership_id=reviewer.id,
        permission_code=APPROVER_PERMISSION,
        facility_id=facility_id,
    ):
        raise QualityDispositionAuthorizationError(
            "The configured reviewer lacks quality.dispositions.approve permission."
        )

    return reviewer


def _resolve_published_policy(
    db: Session,
    *,
    organization_id: UUID,
) -> ApprovalPolicyVersion:
    policy = db.scalar(
        select(ApprovalPolicy)
        .where(
            ApprovalPolicy.organization_id == organization_id,
            ApprovalPolicy.code == APPROVAL_POLICY_CODE,
            ApprovalPolicy.status == "ACTIVE",
        )
        .with_for_update()
    )

    if policy is None:
        raise QualityDispositionConflictError(
            "No active QUALITY_DISPOSITION approval policy is configured."
        )

    versions = db.scalars(
        select(ApprovalPolicyVersion)
        .where(
            ApprovalPolicyVersion.organization_id == organization_id,
            ApprovalPolicyVersion.approval_policy_id == policy.id,
            ApprovalPolicyVersion.status == "PUBLISHED",
        )
        .order_by(ApprovalPolicyVersion.version_number.desc())
        .limit(1)
        .with_for_update()
    ).all()

    if not versions:
        raise QualityDispositionConflictError(
            "The QUALITY_DISPOSITION policy has no published version."
        )

    return versions[0]


def propose_quality_disposition(
    db: Session,
    *,
    organization_id: UUID,
    nonconformance_id: UUID,
    proposer_membership_id: UUID,
    disposition_code: str,
    rationale: str,
) -> QualityDispositionProposalResult:
    """Create a pending disposition and its human approval request.

    The caller owns transaction commit and rollback. This function never
    commits. All created records participate in the caller's transaction.
    """
    if disposition_code not in VALID_DISPOSITIONS:
        raise QualityDispositionConflictError("Unsupported quality disposition code.")

    if (
        not isinstance(rationale, str)
        or not rationale.strip()
        or len(rationale.strip()) > 2000
    ):
        raise QualityDispositionConflictError(
            "Disposition rationale must contain 1–2000 characters."
        )

    organization = db.scalar(
        select(Organization).where(
            Organization.id == organization_id,
            Organization.status == "ACTIVE",
        )
    )

    if organization is None:
        raise QualityDispositionAuthorizationError(
            "An active organization is required."
        )

    nonconformance = db.scalar(
        select(Nonconformance)
        .where(
            Nonconformance.id == nonconformance_id,
            Nonconformance.organization_id == organization_id,
        )
        .with_for_update()
    )

    if nonconformance is None:
        raise QualityDispositionNotFoundError("Nonconformance was not found.")

    if nonconformance.status not in {"OPEN", "UNDER_REVIEW"}:
        raise QualityDispositionConflictError(
            "The nonconformance is not eligible for a new disposition."
        )

    existing_disposition = db.scalar(
        select(QualityDisposition.id).where(
            QualityDisposition.organization_id == organization_id,
            QualityDisposition.nonconformance_id == nonconformance_id,
            QualityDisposition.status == "PENDING_APPROVAL",
        )
    )

    if existing_disposition is not None:
        raise QualityDispositionConflictError(
            "A disposition has already been proposed for this nonconformance."
        )

    hold = db.scalar(
        select(QualityHold)
        .where(
            QualityHold.organization_id == organization_id,
            QualityHold.nonconformance_id == nonconformance_id,
            QualityHold.status == "ACTIVE",
        )
        .with_for_update()
    )

    if hold is None:
        raise QualityDispositionConflictError(
            "An active quality hold is required before proposing a disposition."
        )

    batch_facility_id = db.scalar(
        select(ProductionBatchReference.facility_id).where(
            ProductionBatchReference.id == nonconformance.production_batch_reference_id,
            ProductionBatchReference.organization_id == organization_id,
        )
    )

    if batch_facility_id is None:
        raise QualityDispositionConflictError(
            "The nonconformance references a batch without a valid facility."
        )

    # Lock the organization policy before membership rows.
    # This serializes proposal authorization and avoids cross-membership
    # lock-order deadlocks between concurrent proposals.
    policy_version = _resolve_published_policy(
        db,
        organization_id=organization_id,
    )

    proposer = _require_active_membership(
        db,
        organization_id=organization_id,
        membership_id=proposer_membership_id,
    )

    _validate_proposer(
        db,
        organization_id=organization_id,
        membership=proposer,
        facility_id=batch_facility_id,
    )

    reviewer = _resolve_reviewer(
        db,
        organization_id=organization_id,
        policy_version=policy_version,
        proposer_membership_id=proposer_membership_id,
        facility_id=batch_facility_id,
    )

    now = datetime.now(UTC)
    disposition_id = uuid4()
    approval_request_id = uuid4()

    disposition_number = f"QD-{disposition_id}"

    disposition_reference = BusinessObjectReference(
        organization_id=organization_id,
        source_system_code="ENTERPRISEFLOW_AI",
        object_type_code="QUALITY_DISPOSITION",
        external_record_id=disposition_number,
    )
    db.add(disposition_reference)
    db.flush()

    evidence_snapshot = {
        "nonconformance": {
            "id": str(nonconformance.id),
            "number": nonconformance.nonconformance_number,
            "reason_code": nonconformance.reason_code,
            "severity_code": nonconformance.severity_code,
            "description": nonconformance.description,
            "detected_at": nonconformance.detected_at.isoformat(),
            "failure_evidence": copy.deepcopy(nonconformance.failure_evidence_snapshot),
            "source_snapshot": copy.deepcopy(nonconformance.source_snapshot),
        },
        "quality_hold": {
            "id": str(hold.id),
            "hold_number": hold.hold_number,
            "hold_reason_code": hold.hold_reason_code,
            "hold_description": hold.hold_description,
            "placed_at": hold.placed_at.isoformat(),
        },
        "proposed_disposition": disposition_code,
        "rationale": rationale.strip(),
        "approval_policy_version": {
            "id": str(policy_version.id),
            "version_number": policy_version.version_number,
            "reviewer_membership_id": str(reviewer.id),
        },
        "captured_at": now.isoformat(),
    }

    approval_request = ApprovalRequest(
        id=approval_request_id,
        organization_id=organization_id,
        workflow_task_id=None,
        approval_policy_version_id=policy_version.id,
        business_object_reference_id=disposition_reference.id,
        request_code=f"QD-APP-{approval_request_id}",
        requested_by_membership_id=proposer_membership_id,
        status="PENDING",
        request_reason=rationale.strip(),
        request_snapshot=copy.deepcopy(evidence_snapshot),
        submitted_at=now,
    )
    db.add(approval_request)
    db.flush()

    assignment = ApprovalAssignment(
        organization_id=organization_id,
        approval_request_id=approval_request.id,
        assigned_to_membership_id=reviewer.id,
        assigned_by_membership_id=proposer_membership_id,
        status="PENDING",
        assignment_order=1,
        assigned_at=now,
    )
    db.add(assignment)

    disposition = QualityDisposition(
        id=disposition_id,
        organization_id=organization_id,
        business_object_reference_id=disposition_reference.id,
        nonconformance_id=nonconformance.id,
        approval_request_id=approval_request.id,
        disposition_code=disposition_code,
        status="PENDING_APPROVAL",
        rationale=rationale.strip(),
        evidence_snapshot=evidence_snapshot,
        proposed_by_membership_id=proposer_membership_id,
        proposed_at=now,
    )
    db.add(disposition)

    nonconformance.status = "DISPOSITION_PENDING"

    db.flush()

    return QualityDispositionProposalResult(
        organization_id=organization_id,
        disposition_id=disposition.id,
        approval_request_id=approval_request.id,
        approval_assignment_id=assignment.id,
        reviewer_membership_id=reviewer.id,
    )


@dataclass(frozen=True, slots=True)
class QualityDispositionDecisionResult:
    """Identifiers and outcome of a completed human decision."""

    organization_id: UUID
    disposition_id: UUID
    approval_request_id: UUID
    approval_assignment_id: UUID
    decision: str
    disposition_status: str
    nonconformance_status: str
    quality_hold_released: bool


def decide_quality_disposition(
    db: Session,
    *,
    organization_id: UUID,
    disposition_id: UUID,
    reviewer_membership_id: UUID,
    decision: str,
    comments: str | None = None,
) -> QualityDispositionDecisionResult:
    """Record an assigned human review decision atomically.

    The caller owns transaction commit and rollback.
    AutoUser and other service principals cannot make decisions.
    """
    if decision not in {"APPROVED", "REJECTED"}:
        raise QualityDispositionConflictError("Decision must be APPROVED or REJECTED.")

    if comments is not None and (
        not isinstance(comments, str) or len(comments.strip()) > 2000
    ):
        raise QualityDispositionConflictError(
            "Decision comments must not exceed 2000 characters."
        )

    # Discover the parent NC without locking. The NC is the serialization
    # point shared with proposal processing.
    nonconformance_id = db.scalar(
        select(QualityDisposition.nonconformance_id).where(
            QualityDisposition.id == disposition_id,
            QualityDisposition.organization_id == organization_id,
        )
    )

    if nonconformance_id is None:
        raise QualityDispositionNotFoundError("Quality disposition was not found.")

    nonconformance = db.scalar(
        select(Nonconformance)
        .where(
            Nonconformance.id == nonconformance_id,
            Nonconformance.organization_id == organization_id,
        )
        .with_for_update()
    )

    if nonconformance is None:
        raise QualityDispositionNotFoundError("Nonconformance was not found.")

    disposition = db.scalar(
        select(QualityDisposition)
        .where(
            QualityDisposition.id == disposition_id,
            QualityDisposition.organization_id == organization_id,
            QualityDisposition.nonconformance_id == nonconformance.id,
        )
        .with_for_update()
    )

    if disposition is None:
        raise QualityDispositionNotFoundError("Quality disposition was not found.")

    if disposition.status != "PENDING_APPROVAL":
        raise QualityDispositionConflictError(
            "The quality disposition is no longer pending approval."
        )

    if nonconformance.status != "DISPOSITION_PENDING":
        raise QualityDispositionConflictError(
            "The nonconformance is not awaiting a disposition decision."
        )

    approval_request = db.scalar(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.id == disposition.approval_request_id,
            ApprovalRequest.organization_id == organization_id,
        )
        .with_for_update()
    )

    if approval_request is None:
        raise QualityDispositionConflictError(
            "The disposition approval request was not found."
        )

    if approval_request.status != "PENDING":
        raise QualityDispositionConflictError(
            "The approval request is no longer pending."
        )

    assignment = db.scalar(
        select(ApprovalAssignment)
        .where(
            ApprovalAssignment.organization_id == organization_id,
            ApprovalAssignment.approval_request_id == approval_request.id,
            ApprovalAssignment.assigned_to_membership_id == reviewer_membership_id,
            ApprovalAssignment.status == "PENDING",
        )
        .with_for_update()
    )

    if assignment is None:
        raise QualityDispositionAuthorizationError(
            "The disposition is not assigned to this reviewer."
        )

    if approval_request.requested_by_membership_id == reviewer_membership_id:
        raise QualityDispositionAuthorizationError(
            "The proposer cannot approve their own disposition."
        )

    reviewer = _require_active_membership(
        db,
        organization_id=organization_id,
        membership_id=reviewer_membership_id,
    )

    if reviewer.user_id is None or reviewer.service_principal_id is not None:
        raise QualityDispositionAuthorizationError(
            "Only an active human reviewer may decide a disposition."
        )

    reviewer_user = db.get(User, reviewer.user_id)

    if reviewer_user is None or reviewer_user.status != "ACTIVE":
        raise QualityDispositionAuthorizationError(
            "The reviewer must have an active human user account."
        )

    facility_id = db.scalar(
        select(ProductionBatchReference.facility_id).where(
            ProductionBatchReference.id == nonconformance.production_batch_reference_id,
            ProductionBatchReference.organization_id == organization_id,
        )
    )

    if facility_id is None:
        raise QualityDispositionConflictError(
            "The nonconformance references a batch without a valid facility."
        )

    # Recheck authorization at decision time. Proposal-time authorization
    # is not sufficient because roles and memberships can change.
    if not _has_permission(
        db,
        organization_id=organization_id,
        membership_id=reviewer.id,
        permission_code=APPROVER_PERMISSION,
        facility_id=facility_id,
    ):
        raise QualityDispositionAuthorizationError(
            "The reviewer no longer has quality.dispositions.approve permission."
        )

    now = datetime.now(UTC)
    normalized_comments = comments.strip() if comments else None

    # Persist the approval decision and all lifecycle changes in the
    # caller's transaction.
    approval_decision = ApprovalDecision(
        organization_id=organization_id,
        approval_assignment_id=assignment.id,
        decided_by_membership_id=reviewer.id,
        decision=decision,
        comments=normalized_comments,
        decided_at=now,
    )
    db.add(approval_decision)

    assignment.status = "COMPLETED"
    assignment.completed_at = now

    approval_request.status = decision
    approval_request.completed_at = now

    disposition.status = decision
    disposition.decided_at = now

    if decision == "REJECTED":
        nonconformance.status = "UNDER_REVIEW"
        quality_hold_released = False
    else:
        nonconformance.status = "DISPOSITIONED"
        quality_hold_released = False

        if disposition.disposition_code == "RELEASE":
            hold = db.scalar(
                select(QualityHold)
                .where(
                    QualityHold.organization_id == organization_id,
                    QualityHold.nonconformance_id == nonconformance.id,
                    QualityHold.status == "ACTIVE",
                )
                .with_for_update()
            )

            if hold is None:
                raise QualityDispositionConflictError(
                    "An active quality hold is required to approve RELEASE."
                )

            hold.status = "RELEASED"
            hold.released_at = now
            hold.released_by_membership_id = reviewer.id
            hold.release_reason = (
                normalized_comments or "Released through approved quality disposition."
            )
            hold.release_quality_disposition_id = disposition.id
            quality_hold_released = True

    # Human decision audit event.
    db.add(
        AuditEvent(
            organization_id=organization_id,
            facility_id=facility_id,
            actor_type="HUMAN",
            actor_user_id=reviewer.user_id,
            actor_identifier=None,
            event_type="QUALITY_DISPOSITION",
            action=f"DISPOSITION_{decision}",
            target_type="QUALITY_DISPOSITION",
            target_id=str(disposition.id),
            occurred_at=now,
            outcome="SUCCESS",
            event_metadata={
                "approval_request_id": str(approval_request.id),
                "approval_assignment_id": str(assignment.id),
                "nonconformance_id": str(nonconformance.id),
                "disposition_code": disposition.disposition_code,
                "decision": decision,
                "quality_hold_released": quality_hold_released,
            },
        )
    )

    # A separate event makes the operational hold release independently
    # visible in the audit trail.
    if quality_hold_released:
        db.add(
            AuditEvent(
                organization_id=organization_id,
                facility_id=facility_id,
                actor_type="HUMAN",
                actor_user_id=reviewer.user_id,
                actor_identifier=None,
                event_type="QUALITY_HOLD",
                action="RELEASE_QUALITY_HOLD",
                target_type="QUALITY_HOLD",
                target_id=str(hold.id),
                occurred_at=now,
                outcome="SUCCESS",
                event_metadata={
                    "nonconformance_id": str(nonconformance.id),
                    "quality_disposition_id": str(disposition.id),
                    "approval_request_id": str(approval_request.id),
                },
            )
        )

    db.flush()

    return QualityDispositionDecisionResult(
        organization_id=organization_id,
        disposition_id=disposition.id,
        approval_request_id=approval_request.id,
        approval_assignment_id=assignment.id,
        decision=decision,
        disposition_status=disposition.status,
        nonconformance_status=nonconformance.status,
        quality_hold_released=quality_hold_released,
    )
