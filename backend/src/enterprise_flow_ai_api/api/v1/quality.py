"""Quality inspection API routes."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.ai.embedding_factory import create_embedding_gateway
from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.factory import create_ai_gateway
from enterprise_flow_ai_api.api.dependencies import (
    AuthenticatedPrincipal,
    authorize_nonconformance,
    authorize_production_batch,
    authorize_quality_inspection,
    authorize_quality_sample,
    get_current_principal,
)
from enterprise_flow_ai_api.api.schemas.quality import (
    InspectionMeasurementRecordedResponse,
    InspectionMeasurementRequest,
    QualityDispositionDecisionRequest,
    QualityDispositionDecisionResponse,
    QualityDispositionProposalRequest,
    QualityDispositionProposedResponse,
    QualityInspectionDetailResponse,
    QualityInspectionMeasurementDetailResponse,
    QualityInspectionStartedResponse,
    QualityInspectionStartRequest,
    QualitySampleAISummaryResponse,
    QualitySampleAssistantRequest,
    QualitySampleAssistantResponse,
    QualitySampleInvestigationApprovalAssignmentResponse,
    QualitySampleInvestigationApprovalRequestResponse,
    QualitySampleInvestigationBatchResponse,
    QualitySampleInvestigationDispositionResponse,
    QualitySampleInvestigationFacilityResponse,
    QualitySampleInvestigationHoldResponse,
    QualitySampleInvestigationMeasurementResponse,
    QualitySampleInvestigationNonconformanceResponse,
    QualitySampleInvestigationPlanResponse,
    QualitySampleInvestigationProductResponse,
    QualitySampleInvestigationResponse,
    QualitySampleInvestigationSampleResponse,
)
from enterprise_flow_ai_api.core.permission_catalog import DOCUMENTS_RAG_RETRIEVE
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.services.documents.document_retrieval_governance_service import (
    DocumentRetrievalGovernanceAuthorizationError,
    _require_authorized_human,
)
from enterprise_flow_ai_api.services.documents.document_retrieval_service import (
    DocumentRetrievalInputError,
)
from enterprise_flow_ai_api.services.documents.quality_rag_service import (
    QualityRAGError,
    answer_quality_question,
)
from enterprise_flow_ai_api.services.mqt.quality_agent_runtime import (
    QualityAgentRuntimeError,
    run_quality_team_agent_investigation,
)
from enterprise_flow_ai_api.services.mqt.quality_ai_summary_service import (
    generate_quality_sample_summary,
)
from enterprise_flow_ai_api.services.mqt.quality_assistant_evidence_service import (
    build_quality_assistant_evidence_context,
)
from enterprise_flow_ai_api.services.mqt.quality_disposition_service import (
    QualityDispositionAuthorizationError,
    QualityDispositionConflictError,
    QualityDispositionError,
    QualityDispositionNotFoundError,
    decide_quality_disposition,
    propose_quality_disposition,
)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    MeasurementInput,
    QualityInspectionError,
    QualityInspectionNotFoundError,
    get_quality_inspection,
    get_quality_sample_investigation,
    record_inspection_measurement,
    start_quality_inspection,
)


class QualityTeamAgentInvestigationRequest(BaseModel):
    """A workforce user's request for one sample investigation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sample_number: str = Field(min_length=1, max_length=255)
    question: str = Field(min_length=1, max_length=2000)


class QualityTeamAgentInvestigationResponse(BaseModel):
    """Summary and structured evidence returned by the constrained agent."""

    model_config = ConfigDict(extra="forbid")

    sample_number: str
    tool_name: str
    summary: str
    key_findings: list[str]
    evidence_gaps: list[str]
    investigation: dict[str, Any]
    provider: str
    model: str


router = APIRouter(prefix="/quality", tags=["Quality"])

DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentPrincipal = Annotated[
    AuthenticatedPrincipal,
    Depends(get_current_principal),
]


def _raise_service_error(
    db: Session,
    exc: QualityInspectionError,
) -> None:
    """Roll back and translate application-service errors into HTTP errors."""
    db.rollback()

    if isinstance(exc, QualityInspectionNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(exc),
    ) from exc


def _raise_disposition_service_error(
    db: Session,
    exc: QualityDispositionError,
) -> None:
    """Roll back and translate disposition service errors into HTTP errors."""
    db.rollback()

    if isinstance(exc, QualityDispositionNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    if isinstance(exc, QualityDispositionAuthorizationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(exc),
    ) from exc


@router.post(
    "/production-batches/{batch_id}/inspections",
    response_model=QualityInspectionStartedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_quality_inspection(
    batch_id: UUID,
    request: QualityInspectionStartRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualityInspectionStartedResponse:
    """Start an inspection for an authorized production batch."""
    try:
        batch = authorize_production_batch(
            db,
            principal=principal,
            batch_id=batch_id,
            permission_code="quality.inspections.create",
        )

        result = start_quality_inspection(
            db,
            organization_id=principal.organization.id,
            production_batch_reference_id=batch.id,
            inspection_plan_reference_id=request.inspection_plan_reference_id,
            sampled_by_membership_id=principal.membership.id,
            sampled_at=request.sampled_at,
            sample_identifier=request.sample_identifier,
            customer_requirement_snapshot=request.customer_requirement_snapshot,
            source_snapshot=request.source_snapshot,
        )

        db.commit()

        return QualityInspectionStartedResponse(
            inspection_id=result.inspection_id,
            sample_number=result.sample_number,
            sample_sequence=result.sample_sequence,
            status=result.status,
        )

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/inspections/{inspection_id}/measurements",
    response_model=InspectionMeasurementRecordedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inspection_measurement(
    inspection_id: UUID,
    request: InspectionMeasurementRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> InspectionMeasurementRecordedResponse:
    """Record a measurement for an authorized in-progress inspection."""
    try:
        authorize_quality_inspection(
            db,
            principal=principal,
            inspection_id=inspection_id,
            permission_code="quality.inspections.measurements.record",
        )

        measurement = MeasurementInput(
            measurement_code=request.measurement_code,
            measured_by_membership_id=principal.membership.id,
            measured_at=request.measured_at,
            numeric_value=request.numeric_value,
            text_value=request.text_value,
            tester_passed=request.tester_passed,
            unit_of_measure_code=request.unit_of_measure_code,
            source_snapshot=request.source_snapshot,
        )

        result = record_inspection_measurement(
            db,
            organization_id=principal.organization.id,
            quality_inspection_id=inspection_id,
            measurement=measurement,
            failure_reason_code=request.failure_reason_code,
            failure_description=request.failure_description,
        )

        db.commit()

        return InspectionMeasurementRecordedResponse(
            measurement_id=result.measurement_id,
            measurement_sequence=result.measurement_sequence,
            result_code=result.result_code,
            inspection_status=result.inspection_status,
            nonconformance_number=result.nonconformance_number,
            hold_number=result.hold_number,
        )

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get(
    "/inspections/{inspection_id}",
    response_model=QualityInspectionDetailResponse,
    status_code=status.HTTP_200_OK,
)
def read_quality_inspection(
    inspection_id: UUID,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualityInspectionDetailResponse:
    """Read an inspection and its measurements within the authorized tenant."""
    try:
        authorize_quality_inspection(
            db,
            principal=principal,
            inspection_id=inspection_id,
            permission_code="quality.inspections.read",
            lock=False,
        )

        detail = get_quality_inspection(
            db,
            organization_id=principal.organization.id,
            quality_inspection_id=inspection_id,
        )

        inspection = detail.inspection

        return QualityInspectionDetailResponse(
            inspection_id=inspection.id,
            production_batch_reference_id=(inspection.production_batch_reference_id),
            inspection_plan_reference_id=(inspection.inspection_plan_reference_id),
            sample_sequence=inspection.sample_sequence,
            sample_identifier=inspection.sample_identifier,
            status=inspection.status,
            sampled_at=inspection.sampled_at,
            sampled_by_membership_id=inspection.sampled_by_membership_id,
            completed_at=inspection.completed_at,
            measurements=[
                QualityInspectionMeasurementDetailResponse(
                    measurement_id=item.id,
                    measurement_sequence=item.measurement_sequence,
                    measurement_code=item.measurement_code,
                    measurement_name=item.measurement_name,
                    requirement_scope_code=item.requirement_scope_code,
                    test_method_code=item.test_method_code,
                    numeric_value=item.result_value_numeric,
                    text_value=item.result_value_text,
                    unit_of_measure_code=item.unit_of_measure_code,
                    result_code=item.result_code,
                    measured_at=item.measured_at,
                    measured_by_membership_id=(item.measured_by_membership_id),
                )
                for item in detail.measurements
            ],
        )

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.get(
    "/samples/{sample_number}/investigation",
    response_model=QualitySampleInvestigationResponse,
    status_code=status.HTTP_200_OK,
)
def read_quality_sample_investigation(
    sample_number: str,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualitySampleInvestigationResponse:
    """Return an authorized, read-only investigation for a quality sample."""
    try:
        authorize_quality_sample(
            db,
            principal=principal,
            sample_number=sample_number,
            permission_code="quality.inspections.read",
        )

        result = get_quality_sample_investigation(
            db,
            organization_id=principal.organization.id,
            sample_number=sample_number,
        )

        inspection = result.inspection
        batch = result.batch
        nonconformance = result.nonconformance
        quality_hold = result.quality_hold

        return QualitySampleInvestigationResponse(
            sample=QualitySampleInvestigationSampleResponse(
                sample_number=result.sample_number,
                sample_identifier=inspection.sample_identifier,
                sample_sequence=inspection.sample_sequence,
                status=inspection.status,
                sampled_at=inspection.sampled_at,
                completed_at=inspection.completed_at,
                inspection_plan_snapshot=result.inspection_plan_snapshot,
                customer_requirement_snapshot=result.customer_requirement_snapshot,
            ),
            batch=QualitySampleInvestigationBatchResponse(
                batch_number=batch.batch_number,
                status=batch.status,
                production_started_at=batch.production_started_at,
                production_completed_at=batch.production_completed_at,
                formula_version_code=batch.formula_version_code,
                formula_snapshot=batch.formula_snapshot,
                packaging_configuration_code=batch.packaging_configuration_code,
                packaging_configuration_snapshot=batch.packaging_configuration_snapshot,
                produced_quantity=batch.produced_quantity,
                unit_of_measure_code=batch.unit_of_measure_code,
            ),
            product=QualitySampleInvestigationProductResponse(
                product_code=result.product.product_code,
                product_name=result.product.product_name,
                product_type_code=result.product.product_type_code,
            ),
            facility=QualitySampleInvestigationFacilityResponse(
                facility_code=result.facility.code,
                facility_name=result.facility.name,
            ),
            inspection_plan=QualitySampleInvestigationPlanResponse(
                plan_code=result.inspection_plan.plan_code,
                plan_version_code=result.inspection_plan.plan_version_code,
                status=result.inspection_plan.status,
                effective_from=result.inspection_plan.effective_from,
                effective_to=result.inspection_plan.effective_to,
            ),
            measurements=[
                QualitySampleInvestigationMeasurementResponse(
                    measurement_sequence=item.measurement_sequence,
                    measurement_code=item.measurement_code,
                    measurement_name=item.measurement_name,
                    requirement_scope_code=item.requirement_scope_code,
                    test_method_code=item.test_method_code,
                    numeric_value=item.result_value_numeric,
                    text_value=item.result_value_text,
                    unit_of_measure_code=item.unit_of_measure_code,
                    result_code=item.result_code,
                    measured_at=item.measured_at,
                    requirement_snapshot=item.requirement_snapshot,
                )
                for item in result.measurements
            ],
            nonconformance=(
                QualitySampleInvestigationNonconformanceResponse(
                    nonconformance_number=nonconformance.nonconformance_number,
                    status=nonconformance.status,
                    reason_code=nonconformance.reason_code,
                    severity_code=nonconformance.severity_code,
                    description=nonconformance.description,
                    detected_at=nonconformance.detected_at,
                    failure_evidence_snapshot=nonconformance.failure_evidence_snapshot,
                )
                if nonconformance is not None
                else None
            ),
            quality_hold=(
                QualitySampleInvestigationHoldResponse(
                    hold_number=quality_hold.hold_number,
                    status=quality_hold.status,
                    hold_reason_code=quality_hold.hold_reason_code,
                    hold_description=quality_hold.hold_description,
                    placed_at=quality_hold.placed_at,
                    released_at=quality_hold.released_at,
                    release_reason=quality_hold.release_reason,
                )
                if quality_hold is not None
                else None
            ),
            dispositions=[
                QualitySampleInvestigationDispositionResponse(
                    disposition_code=item.disposition_code,
                    status=item.status,
                    rationale=item.rationale,
                    evidence_snapshot=item.evidence_snapshot,
                    proposed_at=item.proposed_at,
                    decided_at=item.decided_at,
                )
                for item in result.dispositions
            ],
            approval_requests=[
                QualitySampleInvestigationApprovalRequestResponse(
                    request_code=item.request_code,
                    status=item.status,
                    request_reason=item.request_reason,
                    submitted_at=item.submitted_at,
                    completed_at=item.completed_at,
                )
                for item in result.approval_requests
            ],
            approval_assignments=[
                QualitySampleInvestigationApprovalAssignmentResponse(
                    status=item.status,
                    assignment_order=item.assignment_order,
                    assigned_at=item.assigned_at,
                    completed_at=item.completed_at,
                )
                for item in result.approval_assignments
            ],
            evidence_gaps=list(result.evidence_gaps),
        )

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/nonconformances/{nonconformance_id}/dispositions",
    response_model=QualityDispositionProposedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_quality_disposition(
    nonconformance_id: UUID,
    request: QualityDispositionProposalRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualityDispositionProposedResponse:
    """Propose a disposition for an authorized nonconformance."""
    try:
        nonconformance = authorize_nonconformance(
            db,
            principal=principal,
            nonconformance_id=nonconformance_id,
            permission_code="quality.dispositions.propose",
        )

        result = propose_quality_disposition(
            db,
            organization_id=principal.organization.id,
            nonconformance_id=nonconformance.id,
            proposer_membership_id=principal.membership.id,
            disposition_code=request.disposition_code,
            rationale=request.rationale,
        )

        db.commit()

        return QualityDispositionProposedResponse(
            disposition_id=result.disposition_id,
            approval_request_id=result.approval_request_id,
            approval_assignment_id=result.approval_assignment_id,
            reviewer_membership_id=result.reviewer_membership_id,
            status="PENDING_APPROVAL",
        )

    except QualityDispositionError as exc:
        _raise_disposition_service_error(db, exc)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post(
    "/dispositions/{disposition_id}/decision",
    response_model=QualityDispositionDecisionResponse,
)
def decide_quality_disposition_route(
    disposition_id: UUID,
    payload: QualityDispositionDecisionRequest,
    db: Session = Depends(get_db),  # noqa: B008
    principal: AuthenticatedPrincipal = Depends(get_current_principal),  # noqa: B008
) -> QualityDispositionDecisionResponse:
    try:
        result = decide_quality_disposition(
            db,
            organization_id=principal.organization.id,
            disposition_id=disposition_id,
            reviewer_membership_id=principal.membership.id,
            decision=payload.decision,
            comments=payload.comments,
        )
        db.commit()
    except QualityDispositionNotFoundError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QualityDispositionAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except QualityDispositionConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except QualityDispositionError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    return QualityDispositionDecisionResponse(
        disposition_id=result.disposition_id,
        approval_request_id=result.approval_request_id,
        approval_assignment_id=result.approval_assignment_id,
        decision=result.decision,
        disposition_status=result.disposition_status,
        nonconformance_status=result.nonconformance_status,
        quality_hold_released=result.quality_hold_released,
    )


@router.post(
    "/samples/{sample_number}/ai-summary",
    response_model=QualitySampleAISummaryResponse,
    status_code=status.HTTP_200_OK,
)
async def create_quality_sample_ai_summary(
    sample_number: str,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualitySampleAISummaryResponse:
    """Generate an AI summary for an authorized quality sample."""

    try:
        # Resolve the sample and enforce its production-batch facility scope.
        authorize_quality_sample(
            db,
            principal=principal,
            sample_number=sample_number,
            permission_code="quality.inspections.read",
        )

        # Retrieve evidence from the server, never from the client.
        investigation = get_quality_sample_investigation(
            db,
            organization_id=principal.organization.id,
            sample_number=sample_number,
        )

        gateway = create_ai_gateway()
        result = await generate_quality_sample_summary(
            investigation,
            gateway,
        )

        return QualitySampleAISummaryResponse(
            sample_number=sample_number,
            summary=result.text,
            provider=result.provider,
            model=result.model,
        )

    except HTTPException:
        db.rollback()
        raise

    except QualityInspectionError as exc:
        _raise_service_error(db, exc)

    except AITimeoutError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The AI quality summary request timed out.",
        ) from exc

    except AIConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI quality summary service is not configured.",
        ) from exc

    except AIError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI quality summary could not be generated.",
        ) from exc

    except Exception:
        db.rollback()
        raise



@router.post(
    "/agent/investigations",
    response_model=QualityTeamAgentInvestigationResponse,
    status_code=status.HTTP_200_OK,
)
async def run_quality_team_agent(
    request: QualityTeamAgentInvestigationRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualityTeamAgentInvestigationResponse:
    """Run the allow-listed, read-only Quality Team Agent investigation flow."""
    try:
        normalized_sample_number = request.sample_number.strip().upper()
        authorize_quality_sample(
            db,
            principal=principal,
            sample_number=normalized_sample_number,
            permission_code="quality.inspections.read",
        )
        # Reject unauthorized or missing samples before making any provider call.
        db.rollback()

        ai_gateway = create_ai_gateway()
        result = await run_quality_team_agent_investigation(
            db,
            principal=principal,
            sample_number=normalized_sample_number,
            question=request.question,
            ai_gateway=ai_gateway,
            before_response=db.rollback,
        )
        return QualityTeamAgentInvestigationResponse(
            sample_number=normalized_sample_number,
            tool_name=result.tool_name,
            summary=result.summary,
            key_findings=list(result.key_findings),
            evidence_gaps=list(result.evidence_gaps),
            investigation=result.investigation,
            provider=result.provider,
            model=result.model,
        )
    except HTTPException:
        db.rollback()
        raise
    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except AITimeoutError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The Quality Team Agent request timed out.",
        ) from exc
    except AIConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The Quality Team Agent is not configured.",
        ) from exc
    except AIError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The Quality Team Agent could not complete the investigation.",
        ) from exc
    except QualityAgentRuntimeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "The Quality Team Agent returned an invalid tool or response payload."
            ),
        ) from exc
    except Exception:
        db.rollback()
        raise


@router.post(
    "/samples/{sample_number}/assistant",
    response_model=QualitySampleAssistantResponse,
    status_code=status.HTTP_200_OK,
)
async def ask_quality_sample_assistant(
    sample_number: str,
    request: QualitySampleAssistantRequest,
    db: DatabaseSession,
    principal: CurrentPrincipal,
) -> QualitySampleAssistantResponse:
    """Answer a sample question using authorized operational and approved MQT evidence."""
    try:
        authorize_quality_sample(
            db,
            principal=principal,
            sample_number=sample_number,
            permission_code="quality.inspections.read",
        )
        investigation = get_quality_sample_investigation(
            db,
            organization_id=principal.organization.id,
            sample_number=sample_number,
        )

        context = build_quality_assistant_evidence_context(
            db,
            organization_id=principal.organization.id,
            sample_number=sample_number,
        )
        quality_evidence = context.evidence
        organization_id = principal.organization.id
        membership_id = principal.membership.id
        facility_id = investigation.facility.id
        _require_authorized_human(
            db,
            organization_id=organization_id,
            membership_id=membership_id,
            permission_code=DOCUMENTS_RAG_RETRIEVE.code,
            facility_id=facility_id,
        )
        # Release the read-only authorization/investigation transaction before
        # making external provider calls. Retrieval rechecks authorization.
        db.rollback()

        embedding_gateway = create_embedding_gateway()
        ai_gateway = create_ai_gateway()
        result = await answer_quality_question(
            db,
            organization_id=organization_id,
            membership_id=membership_id,
            facility_id=facility_id,
            question=request.question,
            embedding_gateway=embedding_gateway,
            ai_gateway=ai_gateway,
            quality_evidence=quality_evidence,
            before_generation=db.rollback,
            additional_chunk_set_ids=context.coa_chunk_set_ids,
        )

        return QualitySampleAssistantResponse(
            sample_number=sample_number,
            answer=result.answer,
            status=result.status,
            citations=[
                {
                    "source_id": citation.source_id,
                    "document_id": citation.document_id,
                    "document_title": citation.document_title,
                    "document_version": citation.document_version,
                    "chunk_id": citation.chunk_id,
                    "chunk_set_id": citation.chunk_set_id,
                    "page_start": citation.page_start,
                    "page_end": citation.page_end,
                    "section_path": citation.section_path,
                }
                for citation in result.citations
            ],
            provider=result.provider,
            model=result.model,
        )

    except HTTPException:
        db.rollback()
        raise
    except QualityInspectionError as exc:
        _raise_service_error(db, exc)
    except DocumentRetrievalGovernanceAuthorizationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to retrieve approved quality documents.",
        ) from exc
    except (QualityRAGError, DocumentRetrievalInputError) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except AITimeoutError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The Quality Assistant request timed out.",
        ) from exc
    except AIConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The Quality Assistant is not configured.",
        ) from exc
    except AIError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The Quality Assistant could not generate a grounded answer.",
        ) from exc
    except Exception:
        db.rollback()
        raise
