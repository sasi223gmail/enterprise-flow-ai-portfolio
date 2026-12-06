"""Read-only customer specification catalogue and deterministic resolver API."""
from datetime import date
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session
from enterprise_flow_ai_api.api.dependencies import AuthenticatedPrincipal, get_current_principal, require_permission
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import Customer
from enterprise_flow_ai_api.services.mqt.customer_specification_service import CustomerSpecificationAmbiguousError, CustomerSpecificationNotFoundError, resolve_customer_specification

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
    require_permission(db, principal=principal, permission_code="quality.inspections.read", facility_id=None)
    rows = db.scalars(select(Customer).where(Customer.organization_id == principal.organization.id, Customer.status == "ACTIVE").order_by(Customer.customer_code)).all()
    return [CustomerListItem(customer_code=row.customer_code, display_name=row.display_name, is_synthetic=row.is_synthetic) for row in rows]

@router.get("/customers/{customer_code}/products/{product_code}/specification", response_model=ResolvedSpecificationResponse)
def read_resolved_customer_specification(customer_code: str, product_code: str, db: DB, principal: PRINCIPAL, effective_on: date = Query(default_factory=date.today)) -> ResolvedSpecificationResponse:
    """Resolve product-specific customer, customer-global, then Northstar fallback."""
    require_permission(db, principal=principal, permission_code="quality.inspections.read", facility_id=None)
    try:
        result = resolve_customer_specification(db, organization_id=principal.organization.id, customer_code=customer_code, product_code=product_code, effective_on=effective_on)
    except CustomerSpecificationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CustomerSpecificationAmbiguousError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    spec = result.specification
    return ResolvedSpecificationResponse(
        customer_code=result.customer_code, customer_name=result.customer_name, product_code=result.product_code,
        effective_on=effective_on, resolution_level=result.resolution_level, fallback_required=result.fallback_required,
        found=spec is not None, specification_number=spec.specification_number if spec else None,
        title=spec.title if spec else None, revision=spec.revision if spec else None, scope_code=spec.scope_code if spec else None,
        effective_from=spec.effective_from if spec else None, effective_to=spec.effective_to if spec else None,
        source_document_id=str(spec.source_document_id) if spec else None,
        source_chunk_set_id=str(spec.source_chunk_set_id) if spec else None,
        source_document_version=spec.source_document_version if spec else None,
        source_page_start=spec.source_page_start if spec else None, source_page_end=spec.source_page_end if spec else None,
        source_section_path=spec.source_section_path if spec else None,
        requirements=[SpecificationRequirementItem(requirement_code=r.requirement_code, requirement_name=r.requirement_name,
            minimum_value=str(r.minimum_value) if r.minimum_value is not None else None,
            maximum_value=str(r.maximum_value) if r.maximum_value is not None else None,
            unit_of_measure_code=r.unit_of_measure_code, test_method_code=r.test_method_code,
            source_page=r.source_page, source_section=r.source_section) for r in result.requirements],
    )
