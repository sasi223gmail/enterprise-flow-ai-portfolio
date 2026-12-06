"""Deterministic customer/product specification resolution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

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
    are fallback levels only when no customer-specific level applies.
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
