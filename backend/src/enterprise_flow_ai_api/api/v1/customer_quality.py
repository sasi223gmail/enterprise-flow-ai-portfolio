"""Read-only customer specification catalogue and deterministic resolver API."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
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
    authorize_production_batch,
    authorize_quality_sample,
    get_current_principal,
    require_permission,
)
from enterprise_flow_ai_api.core.permission_catalog import DOCUMENTS_RAG_RETRIEVE
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.models.mqt import ProductionBatchReference
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import Customer
from enterprise_flow_ai_api.services.documents.document_retrieval_governance_service import (
    DocumentRetrievalGovernanceAuthorizationError,
    _require_authorized_human,
    resolve_authorized_facility_scope,
)
from enterprise_flow_ai_api.services.documents.quality_rag_service import (
    SPECIFICATION_QUESTION_PATTERN,
    answer_quality_question,
)
from enterprise_flow_ai_api.services.mqt.customer_specification_service import (
    CustomerSpecificationAmbiguousError,
    CustomerSpecificationNotFoundError,
    resolve_customer_specification,
    resolve_northstar_product_specification,
)
from enterprise_flow_ai_api.services.mqt.quality_assistant_evidence_service import (
    build_quality_assistant_evidence_context,
    extract_quality_context_identifiers,
)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    QualityInspectionError,
    QualityInspectionNotFoundError,
)

router = APIRouter(prefix="/quality", tags=["Customer Quality Specifications"])
DB = Annotated[Session, Depends(get_db)]
PRINCIPAL = Annotated[AuthenticatedPrincipal, Depends(get_current_principal)]


class CustomerListItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_code: str
    display_name: str
    is_synthetic: bool


class SpecificationRequirementItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement_code: str
    requirement_name: str
    minimum_value: str | None
    maximum_value: str | None
    unit_of_measure_code: str
    test_method_code: str | None
    source_page: int | None
    source_section: str | None


class ResolvedSpecificationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_code: str
    customer_name: str
    product_code: str
    effective_on: date
    resolution_level: str
    fallback_required: bool
    found: bool
    specification_number: str | None = None
    title: str | None = None
    revision: str | None = None
    scope_code: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    source_document_id: str | None = None
    source_chunk_set_id: str | None = None
    source_document_version: int | None = None
    source_page_start: int | None = None
    source_page_end: int | None = None
    source_section_path: str | None = None
    requirements: list[SpecificationRequirementItem]


@router.get("/customers", response_model=list[CustomerListItem])
def list_quality_customers(db: DB, principal: PRINCIPAL) -> list[CustomerListItem]:
    """List active customers in the authenticated organization."""
    require_permission(
        db,
        principal=principal,
        permission_code="quality.customers.read",
        facility_id=None,
    )
    rows = db.scalars(
        select(Customer)
        .where(
            Customer.organization_id == principal.organization.id,
            Customer.status == "ACTIVE",
        )
        .order_by(Customer.customer_code)
    ).all()
    return [
        CustomerListItem(
            customer_code=row.customer_code,
            display_name=row.display_name,
            is_synthetic=row.is_synthetic,
        )
        for row in rows
    ]


@router.get(
    "/customers/{customer_code}/products/{product_code}/specification",
    response_model=ResolvedSpecificationResponse,
)
def read_resolved_customer_specification(
    customer_code: str,
    product_code: str,
    db: DB,
    principal: PRINCIPAL,
    effective_on: date | None = None,
) -> ResolvedSpecificationResponse:
    """Resolve product-specific customer, customer-global, then Northstar fallback."""
    require_permission(
        db,
        principal=principal,
        permission_code="quality.inspections.read",
        facility_id=None,
    )
    resolved_date = effective_on or date.today()
    try:
        result = resolve_customer_specification(
            db,
            organization_id=principal.organization.id,
            customer_code=customer_code,
            product_code=product_code,
            effective_on=resolved_date,
        )
    except CustomerSpecificationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CustomerSpecificationAmbiguousError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    spec = result.specification
    return ResolvedSpecificationResponse(
        customer_code=result.customer_code,
        customer_name=result.customer_name,
        product_code=result.product_code,
        effective_on=resolved_date,
        resolution_level=result.resolution_level,
        fallback_required=result.fallback_required,
        found=spec is not None,
        specification_number=spec.specification_number if spec else None,
        title=spec.title if spec else None,
        revision=spec.revision if spec else None,
        scope_code=spec.scope_code if spec else None,
        effective_from=spec.effective_from if spec else None,
        effective_to=spec.effective_to if spec else None,
        source_document_id=str(spec.source_document_id) if spec else None,
        source_chunk_set_id=str(spec.source_chunk_set_id) if spec else None,
        source_document_version=spec.source_document_version if spec else None,
        source_page_start=spec.source_page_start if spec else None,
        source_page_end=spec.source_page_end if spec else None,
        source_section_path=spec.source_section_path if spec else None,
        requirements=[
            SpecificationRequirementItem(
                requirement_code=r.requirement_code,
                requirement_name=r.requirement_name,
                minimum_value=str(r.minimum_value)
                if r.minimum_value is not None
                else None,
                maximum_value=str(r.maximum_value)
                if r.maximum_value is not None
                else None,
                unit_of_measure_code=r.unit_of_measure_code,
                test_method_code=r.test_method_code,
                source_page=r.source_page,
                source_section=r.source_section,
            )
            for r in result.requirements
        ],
    )


class QualityAssistantQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=2000)
    customer_code: str | None = Field(default=None, min_length=6, max_length=20)
    product_code: str | None = Field(default=None, min_length=1, max_length=100)
    effective_on: date = Field(default_factory=date.today)
    sample_number: str | None = Field(default=None, min_length=1, max_length=100)
    batch_number: str | None = Field(default=None, min_length=1, max_length=100)


class QualityAssistantCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    document_id: UUID
    document_title: str
    document_version: int
    chunk_id: UUID
    chunk_set_id: UUID
    page_start: int | None = None
    page_end: int | None = None
    section_path: str | None = None


class QualityAssistantQuestionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str
    status: str
    citations: list[QualityAssistantCitation]
    retrieved_source_ids: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    customer_code: str | None = None
    product_code: str | None = None
    specification_resolution: str | None = None
    sample_number: str | None = None
    batch_number: str | None = None


@router.post("/assistant", response_model=QualityAssistantQuestionResponse)
async def ask_standalone_quality_assistant(
    request: QualityAssistantQuestionRequest,
    db: DB,
    principal: PRINCIPAL,
) -> QualityAssistantQuestionResponse:
    """Answer a general, sample-scoped, or batch-scoped MQT quality question."""
    if not request.question.strip():
        raise HTTPException(status_code=422, detail="Question cannot be blank.")
    if bool(request.customer_code) != bool(request.product_code):
        raise HTTPException(
            status_code=422,
            detail="customer_code and product_code must be supplied together.",
        )
    if request.sample_number is not None and not request.sample_number.strip():
        raise HTTPException(status_code=422, detail="sample_number cannot be blank.")
    if request.batch_number is not None and not request.batch_number.strip():
        raise HTTPException(status_code=422, detail="batch_number cannot be blank.")
    try:
        detected_sample, detected_batch = extract_quality_context_identifiers(
            request.question
        )
        if (
            request.sample_number
            and detected_sample
            and request.sample_number.strip().upper() != detected_sample
        ):
            raise HTTPException(
                status_code=409,
                detail="The sample number in the question conflicts with the selected sample context.",
            )
        if (
            request.batch_number
            and detected_batch
            and request.batch_number.strip().upper() != detected_batch
        ):
            raise HTTPException(
                status_code=409,
                detail="The batch number in the question conflicts with the selected batch context.",
            )
        sample_number = request.sample_number or detected_sample
        batch_number = request.batch_number or detected_batch
        sample_number = sample_number.strip().upper() if sample_number else None
        batch_number = batch_number.strip().upper() if batch_number else None
        facility_id = None
        authorized_batch = None
        if sample_number:
            authorized_batch = authorize_quality_sample(
                db,
                principal=principal,
                sample_number=sample_number,
                permission_code="quality.inspections.read",
            )
            facility_id = authorized_batch.facility_id
            if batch_number and authorized_batch.batch_number != batch_number:
                raise HTTPException(
                    status_code=409,
                    detail="The supplied sample does not belong to the supplied batch.",
                )
        elif batch_number:
            batch = db.scalar(
                select(ProductionBatchReference).where(
                    ProductionBatchReference.organization_id
                    == principal.organization.id,
                    ProductionBatchReference.batch_number == batch_number,
                )
            )
            if batch is None:
                raise HTTPException(
                    status_code=404, detail="Production batch was not found."
                )
            authorized_batch = authorize_production_batch(
                db,
                principal=principal,
                batch_id=batch.id,
                permission_code="quality.inspections.read",
                lock=False,
            )
            facility_id = authorized_batch.facility_id
        else:
            resolve_authorized_facility_scope(
                db,
                organization_id=principal.organization.id,
                membership_id=principal.membership.id,
                permission_codes=(
                    "quality.inspections.read",
                    DOCUMENTS_RAG_RETRIEVE.code,
                ),
            )

        context = None
        if sample_number or batch_number:
            context = build_quality_assistant_evidence_context(
                db,
                organization_id=principal.organization.id,
                sample_number=sample_number,
                batch_number=batch_number,
            )
            if context.batch_id != authorized_batch.id:
                raise HTTPException(
                    status_code=409,
                    detail="Sample/batch context changed during resolution.",
                )

        if facility_id is not None:
            _require_authorized_human(
                db,
                organization_id=principal.organization.id,
                membership_id=principal.membership.id,
                permission_code=DOCUMENTS_RAG_RETRIEVE.code,
                facility_id=facility_id,
            )
        customer_chunk_set_id = None
        resolution = None
        resolved_product_code = request.product_code
        specification_date = request.effective_on

        # For sample/batch questions, the product and effective date come from
        # the authorized operational records, never from the question or model.
        specification_context_required = (
            request.customer_code is not None
            or request.product_code is not None
            or SPECIFICATION_QUESTION_PATTERN.search(request.question) is not None
        )
        if context is not None and specification_context_required:
            product_evidence = (
                context.evidence.get("product") or context.evidence.get("batch") or {}
            )
            actual_product_code = product_evidence.get("product_code")
            if not actual_product_code:
                db.rollback()
                return QualityAssistantQuestionResponse(
                    answer="The authorized sample/batch evidence does not identify a product code. I cannot select a product specification.",
                    status="INSUFFICIENT_EVIDENCE",
                    citations=[],
                    sample_number=sample_number,
                    batch_number=batch_number or context.batch_number,
                )
            if (
                request.product_code
                and request.product_code.strip().upper() != actual_product_code.upper()
            ):
                raise HTTPException(
                    status_code=409,
                    detail="The selected product does not match the product recorded for this sample/batch.",
                )
            resolved_product_code = actual_product_code

            sample_evidence = context.evidence.get("sample") or {}
            batch_evidence = context.evidence.get("batch") or {}
            raw_effective_date = (
                sample_evidence.get("sampled_at")
                or batch_evidence.get("production_started_at")
                or batch_evidence.get("production_completed_at")
            )
            if raw_effective_date:
                if isinstance(raw_effective_date, datetime):
                    specification_date = raw_effective_date.date()
                elif isinstance(raw_effective_date, date):
                    specification_date = raw_effective_date
                else:
                    specification_date = date.fromisoformat(
                        str(raw_effective_date)[:10]
                    )
            else:
                db.rollback()
                return QualityAssistantQuestionResponse(
                    answer="The sample/batch has no recorded sampling or production date. I cannot determine which specification revision was effective.",
                    status="INSUFFICIENT_EVIDENCE",
                    citations=[],
                    customer_code=request.customer_code,
                    product_code=resolved_product_code,
                    sample_number=sample_number,
                    batch_number=batch_number or context.batch_number,
                )

        if request.customer_code and resolved_product_code:
            resolved = resolve_customer_specification(
                db,
                organization_id=principal.organization.id,
                customer_code=request.customer_code,
                product_code=resolved_product_code,
                effective_on=specification_date,
            )
        elif context is not None and SPECIFICATION_QUESTION_PATTERN.search(
            request.question
        ):
            resolved = resolve_northstar_product_specification(
                db,
                organization_id=principal.organization.id,
                product_code=resolved_product_code,
                effective_on=specification_date,
            )
        else:
            resolved = None

        if resolved is not None:
            resolution = resolved.resolution_level
            if resolved.specification is None or not resolved.requirements:
                db.rollback()
                reason = (
                    "No applicable approved product specification is registered"
                    if resolved.specification is None
                    else "The applicable approved specification has no structured requirement records"
                )
                return QualityAssistantQuestionResponse(
                    answer=(
                        f"{reason} for {resolved_product_code} on "
                        f"{specification_date.isoformat()}. I will not substitute "
                        "another product's specification, use inspection-plan "
                        "snapshots as approved limits, or infer acceptance criteria."
                    ),
                    status="INSUFFICIENT_EVIDENCE",
                    citations=[],
                    customer_code=request.customer_code or resolved.customer_code,
                    product_code=resolved_product_code,
                    specification_resolution=resolution,
                    sample_number=sample_number,
                    batch_number=batch_number
                    or (context.batch_number if context else None),
                )
            customer_chunk_set_id = resolved.specification.source_chunk_set_id
            if context is not None:
                context.evidence["applicable_product_specification"] = {
                    "specification_number": resolved.specification.specification_number,
                    "title": resolved.specification.title,
                    "revision": resolved.specification.revision,
                    "resolution_level": resolution,
                    "effective_from": resolved.specification.effective_from,
                    "effective_to": resolved.specification.effective_to,
                    "source_document_version": resolved.specification.source_document_version,
                    "structured_requirements": [
                        {
                            "requirement_code": item.requirement_code,
                            "requirement_name": item.requirement_name,
                            "minimum_value": str(item.minimum_value)
                            if item.minimum_value is not None
                            else None,
                            "maximum_value": str(item.maximum_value)
                            if item.maximum_value is not None
                            else None,
                            "unit_of_measure_code": item.unit_of_measure_code,
                            "test_method_code": item.test_method_code,
                            "source_page": item.source_page,
                            "source_section": item.source_section,
                            "source_snapshot": item.source_snapshot,
                        }
                        for item in resolved.requirements
                    ],
                }

        db.rollback()
        result = await answer_quality_question(
            db,
            organization_id=principal.organization.id,
            membership_id=principal.membership.id,
            facility_id=facility_id,
            question=request.question,
            embedding_gateway=create_embedding_gateway(),
            ai_gateway=create_ai_gateway(),
            quality_evidence=context.evidence if context else None,
            before_generation=db.rollback,
            customer_chunk_set_id=customer_chunk_set_id,
            additional_chunk_set_ids=context.coa_chunk_set_ids if context else (),
            authorization_permission_codes=(
                "quality.inspections.read",
                DOCUMENTS_RAG_RETRIEVE.code,
            ),
        )
        return QualityAssistantQuestionResponse(
            answer=result.answer,
            status=result.status,
            retrieved_source_ids=list(result.retrieved_source_ids),
            citations=[
                QualityAssistantCitation(
                    source_id=item.source_id,
                    document_id=item.document_id,
                    document_title=item.document_title,
                    document_version=item.document_version,
                    chunk_id=item.chunk_id,
                    chunk_set_id=item.chunk_set_id,
                    page_start=item.page_start,
                    page_end=item.page_end,
                    section_path=item.section_path,
                )
                for item in result.citations
            ],
            provider=result.provider,
            model=result.model,
            customer_code=request.customer_code
            or (resolved.customer_code if resolved else None),
            product_code=resolved_product_code,
            specification_resolution=resolution,
            sample_number=sample_number,
            batch_number=batch_number or (context.batch_number if context else None),
        )
    except HTTPException:
        db.rollback()
        raise
    except QualityInspectionError as exc:
        db.rollback()
        code = 404 if isinstance(exc, QualityInspectionNotFoundError) else 409
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except CustomerSpecificationNotFoundError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CustomerSpecificationAmbiguousError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DocumentRetrievalGovernanceAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AIError as exc:
        db.rollback()
        if isinstance(exc, AITimeoutError):
            raise HTTPException(
                status_code=504, detail="Quality Assistant provider timed out."
            ) from exc
        if isinstance(exc, AIConfigurationError):
            raise HTTPException(
                status_code=503, detail="Quality Assistant is not configured."
            ) from exc
        raise HTTPException(
            status_code=502, detail="Quality Assistant provider failed."
        ) from exc
    except Exception:
        db.rollback()
        raise
