"""Deterministic customer/product specification resolution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_extraction import (
    DocumentExtraction,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import DocumentVersion
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import (
    Customer,
    CustomerQualitySpecification,
    CustomerQualitySpecificationRequirement,
)


class CustomerSpecificationError(ValueError):
    """Base error for customer specification resolution."""


class CustomerSpecificationNotFoundError(CustomerSpecificationError):
    """Customer or product does not exist in the organization."""


class CustomerSpecificationAmbiguousError(CustomerSpecificationError):
    """More than one approved specification matches the same precedence level."""


@dataclass(frozen=True, slots=True)
class ResolvedCustomerSpecification:
    customer_code: str
    customer_name: str
    product_code: str
    specification: CustomerQualitySpecification | None
    requirements: tuple[CustomerQualitySpecificationRequirement, ...]
    resolution_level: str
    fallback_required: bool


def _currently_approved_source_exists():
    """Build a correlated eligibility predicate for the exact governed source.

    A customer-specification mapping is usable only while its exact source
    chunk set remains embedded, belongs to the active latest available
    document version, has a successful extraction, and its latest append-only
    retrieval decision is APPROVED. Revoking the source therefore removes the
    mapping from resolution without mutating historical specification data.
    """
    latest_decision_sequence = (
        select(func.max(DocumentRetrievalDecision.decision_sequence))
        .where(
            DocumentRetrievalDecision.organization_id
            == DocumentChunkSet.organization_id,
            DocumentRetrievalDecision.chunk_set_id == DocumentChunkSet.id,
        )
        .correlate(DocumentChunkSet)
        .scalar_subquery()
    )
    latest_available_version = (
        select(func.max(DocumentVersion.version_number))
        .where(
            DocumentVersion.organization_id == DocumentChunkSet.organization_id,
            DocumentVersion.document_id == DocumentChunkSet.document_id,
            DocumentVersion.status == "AVAILABLE",
        )
        .correlate(DocumentChunkSet)
        .scalar_subquery()
    )
    return (
        select(DocumentChunkSet.id)
        .join(
            Document,
            (Document.organization_id == DocumentChunkSet.organization_id)
            & (Document.id == DocumentChunkSet.document_id),
        )
        .join(
            DocumentVersion,
            (DocumentVersion.organization_id == DocumentChunkSet.organization_id)
            & (DocumentVersion.document_id == DocumentChunkSet.document_id)
            & (DocumentVersion.id == DocumentChunkSet.document_version_id),
        )
        .join(
            DocumentExtraction,
            (DocumentExtraction.organization_id == DocumentChunkSet.organization_id)
            & (DocumentExtraction.document_id == DocumentChunkSet.document_id)
            & (DocumentExtraction.document_version_id == DocumentChunkSet.document_version_id)
            & (DocumentExtraction.id == DocumentChunkSet.extraction_id),
        )
        .join(
            DocumentRetrievalDecision,
            (DocumentRetrievalDecision.organization_id == DocumentChunkSet.organization_id)
            & (DocumentRetrievalDecision.chunk_set_id == DocumentChunkSet.id)
            & (DocumentRetrievalDecision.decision_sequence == latest_decision_sequence)
            & (DocumentRetrievalDecision.decision_type == "APPROVED"),
        )
        .where(
            DocumentChunkSet.organization_id == CustomerQualitySpecification.organization_id,
            DocumentChunkSet.id == CustomerQualitySpecification.source_chunk_set_id,
            DocumentChunkSet.document_id == CustomerQualitySpecification.source_document_id,
            DocumentChunkSet.scope_code == "MQT_QUALITY",
            DocumentChunkSet.status == "CHUNKED",
            DocumentChunkSet.embedding_status == "EMBEDDED",
            Document.status == "ACTIVE",
            DocumentVersion.status == "AVAILABLE",
            DocumentVersion.version_number == latest_available_version,
            DocumentVersion.version_number == CustomerQualitySpecification.source_document_version,
            DocumentExtraction.status == "SUCCEEDED",
        )
        .exists()
    )


def resolve_customer_specification(
    db: Session,
    *,
    organization_id: UUID,
    customer_code: str,
    product_code: str,
    effective_on: date,
) -> ResolvedCustomerSpecification:
    """Resolve product-specific, customer-global, then Northstar-default specs.

    Product-specific customer specifications override that customer's global
    specification for that product. Northstar product/global specifications
    are fallback levels only when no eligible customer-specific level applies.
    A mapping whose governed source is revoked or no longer current is ineligible.
    """
    customer = db.scalar(select(Customer).where(
        Customer.organization_id == organization_id,
        Customer.customer_code == customer_code,
        Customer.status == "ACTIVE",
    ))
    if customer is None:
        raise CustomerSpecificationNotFoundError("Customer was not found or is inactive.")

    from enterprise_flow_ai_api.models.mqt.mqt_references import ProductReference
    product = db.scalar(select(ProductReference).where(
        ProductReference.organization_id == organization_id,
        ProductReference.product_code == product_code,
        ProductReference.status == "ACTIVE",
    ))
    if product is None:
        raise CustomerSpecificationNotFoundError("Product was not found or is inactive.")

    levels = (
        ("CUSTOMER_PRODUCT", customer.id, "PRODUCT", product.id, False),
        ("CUSTOMER_GLOBAL", customer.id, "GLOBAL", None, False),
        ("NORTHSTAR_PRODUCT", None, "PRODUCT", product.id, True),
        ("NORTHSTAR_GLOBAL", None, "GLOBAL", None, True),
    )
    for level, spec_customer_id, scope, spec_product_id, is_default in levels:
        statement = select(CustomerQualitySpecification).where(
            CustomerQualitySpecification.organization_id == organization_id,
            CustomerQualitySpecification.customer_id == spec_customer_id,
            CustomerQualitySpecification.is_northstar_default.is_(is_default),
            CustomerQualitySpecification.scope_code == scope,
            CustomerQualitySpecification.product_reference_id == spec_product_id if spec_product_id else CustomerQualitySpecification.product_reference_id.is_(None),
            CustomerQualitySpecification.status == "APPROVED",
            CustomerQualitySpecification.effective_from <= effective_on,
            (CustomerQualitySpecification.effective_to.is_(None) | (CustomerQualitySpecification.effective_to >= effective_on)),
            _currently_approved_source_exists(),
        ).order_by(CustomerQualitySpecification.effective_from.desc(), CustomerQualitySpecification.revision.desc())
        matches = db.scalars(statement).all()
        if len(matches) > 1:
            raise CustomerSpecificationAmbiguousError(f"Multiple effective approved specifications match {level}.")
        if matches:
            spec = matches[0]
            requirements = tuple(db.scalars(select(CustomerQualitySpecificationRequirement).where(
                CustomerQualitySpecificationRequirement.organization_id == organization_id,
                CustomerQualitySpecificationRequirement.specification_id == spec.id,
            ).order_by(CustomerQualitySpecificationRequirement.requirement_code)).all())
            return ResolvedCustomerSpecification(
                customer_code=customer.customer_code,
                customer_name=customer.display_name,
                product_code=product.product_code,
                specification=spec,
                requirements=requirements,
                resolution_level=level,
                fallback_required=is_default,
            )

    return ResolvedCustomerSpecification(
        customer_code=customer.customer_code,
        customer_name=customer.display_name,
        product_code=product.product_code,
        specification=None,
        requirements=(),
        resolution_level="NORTHSTAR_SOURCE_REQUIRED",
        fallback_required=True,
    )


def resolve_northstar_product_specification(
    db: Session,
    *,
    organization_id: UUID,
    product_code: str,
    effective_on: date,
) -> ResolvedCustomerSpecification:
    """Resolve only the Northstar default for the exact product and effective date.

    This path is used when an authorized sample/batch has no customer identity.
    It deliberately does not select a specification by semantic similarity.
    """
    from enterprise_flow_ai_api.models.mqt.mqt_references import ProductReference

    product = db.scalar(
        select(ProductReference).where(
            ProductReference.organization_id == organization_id,
            ProductReference.product_code == product_code,
            ProductReference.status == "ACTIVE",
        )
    )
    if product is None:
        raise CustomerSpecificationNotFoundError(
            "Product was not found or is inactive."
        )

    matches = db.scalars(
        select(CustomerQualitySpecification)
        .where(
            CustomerQualitySpecification.organization_id == organization_id,
            CustomerQualitySpecification.customer_id.is_(None),
            CustomerQualitySpecification.is_northstar_default.is_(True),
            CustomerQualitySpecification.scope_code == "PRODUCT",
            CustomerQualitySpecification.product_reference_id == product.id,
            CustomerQualitySpecification.status == "APPROVED",
            CustomerQualitySpecification.effective_from <= effective_on,
            (
                CustomerQualitySpecification.effective_to.is_(None)
                | (CustomerQualitySpecification.effective_to >= effective_on)
            ),
            _currently_approved_source_exists(),
        )
        .order_by(
            CustomerQualitySpecification.effective_from.desc(),
            CustomerQualitySpecification.revision.desc(),
        )
    ).all()
    if len(matches) > 1:
        raise CustomerSpecificationAmbiguousError(
            "Multiple effective Northstar product specifications match."
        )

    spec = matches[0] if matches else None
    requirements = (
        tuple(
            db.scalars(
                select(CustomerQualitySpecificationRequirement)
                .where(
                    CustomerQualitySpecificationRequirement.organization_id
                    == organization_id,
                    CustomerQualitySpecificationRequirement.specification_id
                    == spec.id,
                )
                .order_by(
                    CustomerQualitySpecificationRequirement.requirement_code
                )
            ).all()
        )
        if spec is not None
        else ()
    )
    return ResolvedCustomerSpecification(
        customer_code="NORTHSTAR_DEFAULT",
        customer_name="Northstar default",
        product_code=product.product_code,
        specification=spec,
        requirements=requirements,
        resolution_level=(
            "NORTHSTAR_PRODUCT" if spec is not None else "NORTHSTAR_SOURCE_REQUIRED"
        ),
        fallback_required=True,
    )
