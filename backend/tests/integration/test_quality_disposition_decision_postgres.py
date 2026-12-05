"""PostgreSQL integration tests for human quality disposition decisions."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.audit.audit_event import AuditEvent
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
from enterprise_flow_ai_api.models.mqt import (
    Nonconformance,
    ProductionBatchReference,
    QualityDisposition,
    QualityHold,
    QualityInspection,
)
from enterprise_flow_ai_api.models.mqt.inspection_plan_reference import (
    InspectionPlanReference,
)
from enterprise_flow_ai_api.models.mqt.mqt_references import ProductReference
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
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
from enterprise_flow_ai_api.services.mqt.quality_disposition_service import (
    decide_quality_disposition,
    propose_quality_disposition,
)


def _business_reference(
    session: Session,
    organization_id,
    object_type: str,
    external_id: str,
) -> BusinessObjectReference:
    reference = BusinessObjectReference(
        organization_id=organization_id,
        source_system_code="INTEGRATION_TEST",
        object_type_code=object_type,
        external_record_id=external_id,
    )
    session.add(reference)
    session.flush()
    return reference


def _permission(session: Session, code: str) -> Permission:
    permission = session.scalar(select(Permission).where(Permission.code == code))
    if permission is None:
        permission = Permission(
            code=code,
            name=code,
            status="ACTIVE",
        )
        session.add(permission)
        session.flush()
    return permission


def _create_pending_release(session: Session) -> dict:
    """Create a complete real PostgreSQL proposal and its approval assignment."""
    now = datetime.now(UTC)

    organization = Organization(
        code=f"QD-IT-{uuid4().hex[:16]}",
        name="Quality Disposition Integration Test",
        status="ACTIVE",
    )
    session.add(organization)
    session.flush()

    facility = Facility(
        organization_id=organization.id,
        code=f"FAC-{uuid4().hex[:10]}",
        name="Integration Test Facility",
        status="ACTIVE",
    )
    proposer_user = User(
        email=f"proposer-{uuid4().hex}@integration.test",
        display_name="Integration Test Proposer",
        status="ACTIVE",
    )
    reviewer_user = User(
        email=f"reviewer-{uuid4().hex}@integration.test",
        display_name="Integration Test Reviewer",
        status="ACTIVE",
    )
    session.add_all([facility, proposer_user, reviewer_user])
    session.flush()

    proposer_membership = OrganizationMembership(
        organization_id=organization.id,
        user_id=proposer_user.id,
        status="ACTIVE",
    )
    reviewer_membership = OrganizationMembership(
        organization_id=organization.id,
        user_id=reviewer_user.id,
        status="ACTIVE",
    )
    session.add_all([proposer_membership, reviewer_membership])
    session.flush()

    role = Role(
        organization_id=organization.id,
        code=f"QD-IT-REVIEWER-{uuid4().hex[:8]}",
        name="Quality Disposition Integration Test Role",
        status="ACTIVE",
    )
    session.add(role)
    session.flush()

    propose_permission = _permission(
        session,
        "quality.dispositions.propose",
    )
    approve_permission = _permission(
        session,
        "quality.dispositions.approve",
    )
    session.add_all(
        [
            RolePermission(
                organization_id=organization.id,
                role_id=role.id,
                permission_id=propose_permission.id,
            ),
            RolePermission(
                organization_id=organization.id,
                role_id=role.id,
                permission_id=approve_permission.id,
            ),
            UserRoleAssignment(
                organization_id=organization.id,
                membership_id=proposer_membership.id,
                role_id=role.id,
                facility_id=None,
                status="ACTIVE",
            ),
            UserRoleAssignment(
                organization_id=organization.id,
                membership_id=reviewer_membership.id,
                role_id=role.id,
                facility_id=None,
                status="ACTIVE",
            ),
        ]
    )
    session.flush()

    policy = ApprovalPolicy(
        organization_id=organization.id,
        code="QUALITY_DISPOSITION",
        name="Quality Disposition Approval",
        status="ACTIVE",
    )
    session.add(policy)
    session.flush()

    policy_version = ApprovalPolicyVersion(
        organization_id=organization.id,
        approval_policy_id=policy.id,
        version_number=1,
        policy_data={
            "reviewer_membership_id": str(reviewer_membership.id),
        },
        status="PUBLISHED",
        created_by_membership_id=proposer_membership.id,
        published_at=now,
    )
    session.add(policy_version)
    session.flush()

    product_object = _business_reference(
        session, organization.id, "PRODUCT", f"PRODUCT-{uuid4().hex}"
    )
    batch_object = _business_reference(
        session, organization.id, "PRODUCTION_BATCH", f"BATCH-{uuid4().hex}"
    )
    order_object = _business_reference(
        session, organization.id, "PRODUCTION_ORDER", f"ORDER-{uuid4().hex}"
    )
    plan_object = _business_reference(
        session, organization.id, "INSPECTION_PLAN", f"PLAN-{uuid4().hex}"
    )
    inspection_object = _business_reference(
        session, organization.id, "QUALITY_INSPECTION", f"INSPECTION-{uuid4().hex}"
    )
    nc_object = _business_reference(
        session, organization.id, "NONCONFORMANCE", f"NC-{uuid4().hex}"
    )
    hold_object = _business_reference(
        session, organization.id, "QUALITY_HOLD", f"HOLD-{uuid4().hex}"
    )

    product = ProductReference(
        organization_id=organization.id,
        business_object_reference_id=product_object.id,
        product_code=f"PROD-{uuid4().hex[:10]}",
        product_name="Integration Test Finished Product",
        product_type_code="FINISHED_GOOD",
        status="ACTIVE",
        base_unit_of_measure_code="LB",
    )
    session.add(product)
    session.flush()

    batch = ProductionBatchReference(
        organization_id=organization.id,
        business_object_reference_id=batch_object.id,
        product_reference_id=product.id,
        production_order_business_object_reference_id=order_object.id,
        batch_number=f"BATCH-{uuid4().hex[:12]}",
        facility_id=facility.id,
        status="RELEASED",
        formula_version_code="FORMULA-V1",
        formula_snapshot={"version": "V1"},
        packaging_configuration_code="PACK-V1",
        packaging_configuration_snapshot={"version": "V1"},
    )
    session.add(batch)
    session.flush()

    plan = InspectionPlanReference(
        organization_id=organization.id,
        business_object_reference_id=plan_object.id,
        product_reference_id=product.id,
        plan_code="IT-QUALITY-PLAN",
        plan_version_code="V1",
        status="ACTIVE",
        plan_snapshot={"tests": ["PH"]},
    )
    session.add(plan)
    session.flush()

    inspection = QualityInspection(
        organization_id=organization.id,
        business_object_reference_id=inspection_object.id,
        production_batch_reference_id=batch.id,
        inspection_plan_reference_id=plan.id,
        sample_sequence=1,
        sample_identifier="IT-SAMPLE-001",
        status="FAILED",
        sampled_at=now,
        sampled_by_membership_id=proposer_membership.id,
        completed_at=now,
        inspection_plan_snapshot={"tests": ["PH"]},
        customer_requirement_snapshot=None,
        source_snapshot={"source": "integration-test"},
    )
    session.add(inspection)
    session.flush()

    nonconformance = Nonconformance(
        organization_id=organization.id,
        business_object_reference_id=nc_object.id,
        production_batch_reference_id=batch.id,
        quality_inspection_id=inspection.id,
        nonconformance_number=f"NC-{uuid4().hex[:12]}",
        status="OPEN",
        reason_code="SPECIFICATION_FAILURE",
        severity_code="MEDIUM",
        description="Integration test failed inspection",
        detected_at=now,
        detected_by_membership_id=proposer_membership.id,
        failure_evidence_snapshot={"measurement": "PH", "value": "4.2"},
        source_snapshot={"source": "integration-test"},
    )
    session.add(nonconformance)
    session.flush()

    hold = QualityHold(
        organization_id=organization.id,
        business_object_reference_id=hold_object.id,
        production_batch_reference_id=batch.id,
        nonconformance_id=nonconformance.id,
        hold_number=f"HOLD-{uuid4().hex[:12]}",
        status="ACTIVE",
        hold_reason_code="FAILED_INSPECTION",
        hold_description="Integration test quality hold",
        placed_at=now,
        placed_by_membership_id=proposer_membership.id,
    )
    session.add(hold)
    session.flush()

    proposal = propose_quality_disposition(
        session,
        organization_id=organization.id,
        nonconformance_id=nonconformance.id,
        proposer_membership_id=proposer_membership.id,
        disposition_code="RELEASE",
        rationale="Integration test release proposal.",
    )

    return {
        "organization_id": organization.id,
        "facility_id": facility.id,
        "proposer_membership_id": proposer_membership.id,
        "reviewer_membership_id": reviewer_membership.id,
        "nonconformance_id": nonconformance.id,
        "hold_id": hold.id,
        "proposal": proposal,
    }


@pytest.mark.parametrize(
    (
        "decision",
        "expected_disposition_status",
        "expected_nonconformance_status",
        "expected_hold_status",
        "expected_audit_events",
    ),
    [
        ("APPROVED", "APPROVED", "DISPOSITIONED", "RELEASED", 2),
        ("REJECTED", "REJECTED", "UNDER_REVIEW", "ACTIVE", 1),
    ],
)
def test_postgres_quality_disposition_human_decision_persists_lifecycle(
    db_session: Session,
    decision: str,
    expected_disposition_status: str,
    expected_nonconformance_status: str,
    expected_hold_status: str,
    expected_audit_events: int,
) -> None:
    setup = _create_pending_release(db_session)
    proposal = setup["proposal"]

    result = decide_quality_disposition(
        db_session,
        organization_id=setup["organization_id"],
        disposition_id=proposal.disposition_id,
        reviewer_membership_id=setup["reviewer_membership_id"],
        decision=decision,
        comments="Reviewed by PostgreSQL integration test.",
    )

    assert result.decision == decision
    assert result.disposition_status == expected_disposition_status
    assert result.nonconformance_status == expected_nonconformance_status
    assert result.quality_hold_released is (decision == "APPROVED")

    disposition = db_session.get(QualityDisposition, proposal.disposition_id)
    nonconformance = db_session.get(Nonconformance, setup["nonconformance_id"])
    hold = db_session.get(QualityHold, setup["hold_id"])
    approval_request = db_session.get(ApprovalRequest, proposal.approval_request_id)
    assignment = db_session.get(ApprovalAssignment, proposal.approval_assignment_id)

    assert disposition is not None
    assert disposition.status == expected_disposition_status
    assert disposition.decided_at is not None

    assert nonconformance is not None
    assert nonconformance.status == expected_nonconformance_status

    assert hold is not None
    assert hold.status == expected_hold_status

    assert approval_request is not None
    assert approval_request.status == decision
    assert approval_request.completed_at is not None

    assert assignment is not None
    assert assignment.status == "COMPLETED"
    assert assignment.completed_at is not None

    approval_decision = db_session.scalar(
        select(ApprovalDecision).where(
            ApprovalDecision.organization_id == setup["organization_id"],
            ApprovalDecision.approval_assignment_id == assignment.id,
        )
    )
    assert approval_decision is not None
    assert approval_decision.decision == decision
    assert (
        approval_decision.decided_by_membership_id == (setup["reviewer_membership_id"])
    )
    assert approval_decision.comments == ("Reviewed by PostgreSQL integration test.")

    audit_events = db_session.scalars(
        select(AuditEvent).where(
            AuditEvent.organization_id == setup["organization_id"],
            AuditEvent.target_id.in_([str(disposition.id), str(hold.id)]),
        )
    ).all()
    assert len(audit_events) == expected_audit_events

    actions = {event.action for event in audit_events}
    assert f"DISPOSITION_{decision}" in actions

    if decision == "APPROVED":
        assert hold.released_at is not None
        assert hold.released_by_membership_id == (setup["reviewer_membership_id"])
        assert hold.release_quality_disposition_id == disposition.id
        assert "RELEASE_QUALITY_HOLD" in actions
    else:
        assert hold.released_at is None
        assert hold.released_by_membership_id is None
        assert hold.release_quality_disposition_id is None

    # The service must leave transaction ownership to its caller.
    assert db_session.in_transaction()
