"""Unit tests for customer/product specification precedence."""

from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.services.mqt.customer_specification_service import (
    CustomerSpecificationAmbiguousError,
    resolve_customer_specification,
)


def test_product_specific_customer_spec_precedes_customer_global(monkeypatch):
    customer_id, product_id, org_id = uuid4(), uuid4(), uuid4()
    product_spec = SimpleNamespace(id=uuid4(), revision="B")
    global_spec = SimpleNamespace(id=uuid4(), revision="A")
    customer = SimpleNamespace(id=customer_id, customer_code="MARS01", display_name="Mars")
    product = SimpleNamespace(id=product_id, product_code="NS-CHIPS")
    class FakeScalars:
        def __init__(self, rows): self.rows = rows
        def all(self): return self.rows
    class FakeDB:
        def __init__(self): self.calls = 0
        def scalar(self, stmt):
            self.calls += 1
            return customer if self.calls == 1 else product
        def scalars(self, stmt):
            self.calls += 1
            return FakeScalars([product_spec] if self.calls == 3 else [global_spec])
    resolved = resolve_customer_specification(
        FakeDB(), organization_id=org_id, customer_code="MARS01",
        product_code="NS-CHIPS", effective_on=date(2026, 12, 5),
    )
    assert resolved.specification is product_spec
    assert resolved.resolution_level == "CUSTOMER_PRODUCT"
    assert not resolved.fallback_required


def test_northstar_global_is_selected_after_customer_levels(monkeypatch):
    org_id = uuid4()
    customer = SimpleNamespace(id=uuid4(), customer_code="MARS01", display_name="Mars")
    product = SimpleNamespace(id=uuid4(), product_code="NS-CHIPS")
    default_spec = SimpleNamespace(id=uuid4(), revision="NS-1")
    class FakeScalars:
        def __init__(self, rows): self.rows = rows
        def all(self): return self.rows
    class FakeDB:
        def __init__(self): self.scalar_calls = 0; self.spec_calls = 0
        def scalar(self, stmt):
            self.scalar_calls += 1
            return customer if self.scalar_calls == 1 else product
        def scalars(self, stmt):
            self.spec_calls += 1
            return FakeScalars([default_spec] if self.spec_calls == 4 else [])
    resolved = resolve_customer_specification(
        FakeDB(), organization_id=org_id, customer_code="MARS01",
        product_code="NS-CHIPS", effective_on=date(2026, 12, 5),
    )
    assert resolved.specification is default_spec
    assert resolved.resolution_level == "NORTHSTAR_GLOBAL"
    assert resolved.fallback_required


def test_ambiguous_approved_specifications_fail_closed(monkeypatch):
    customer = SimpleNamespace(id=uuid4(), customer_code="MARS01", display_name="Mars")
    product = SimpleNamespace(id=uuid4(), product_code="NS-CHIPS")
    class FakeScalars:
        def all(self): return [SimpleNamespace(id=uuid4()), SimpleNamespace(id=uuid4())]
    class FakeDB:
        calls = 0
        def scalar(self, stmt):
            self.calls += 1
            return customer if self.calls == 1 else product
        def scalars(self, stmt): return FakeScalars()
    with pytest.raises(CustomerSpecificationAmbiguousError):
        resolve_customer_specification(
            FakeDB(), organization_id=uuid4(), customer_code="MARS01",
            product_code="NS-CHIPS", effective_on=date(2026, 12, 5),
        )


@pytest.mark.parametrize(
    ("matching_level_call", "expected_level"),
    [
        (2, "CUSTOMER_GLOBAL"),
        (3, "NORTHSTAR_PRODUCT"),
    ],
)
def test_customer_global_and_northstar_product_precedence_levels(
    matching_level_call, expected_level
):
    org_id = uuid4()
    customer = SimpleNamespace(id=uuid4(), customer_code="MARS01", display_name="Mars")
    product = SimpleNamespace(id=uuid4(), product_code="NS-CHIPS")
    expected_spec = SimpleNamespace(id=uuid4(), revision="A")

    class FakeScalars:
        def __init__(self, rows):
            self.rows = rows

        def all(self):
            return self.rows

    class FakeDB:
        def __init__(self):
            self.scalar_calls = 0
            self.spec_calls = 0

        def scalar(self, stmt):
            self.scalar_calls += 1
            return customer if self.scalar_calls == 1 else product

        def scalars(self, stmt):
            self.spec_calls += 1
            return FakeScalars([expected_spec] if self.spec_calls == matching_level_call else [])

    resolved = resolve_customer_specification(
        FakeDB(),
        organization_id=org_id,
        customer_code="MARS01",
        product_code="NS-CHIPS",
        effective_on=date(2026, 12, 6),
    )

    assert resolved.specification is expected_spec
    assert resolved.resolution_level == expected_level
    assert resolved.fallback_required is (expected_level.startswith("NORTHSTAR"))

def test_northstar_product_resolver_requires_exact_product_and_returns_requirements():
    from enterprise_flow_ai_api.services.mqt.customer_specification_service import (
        resolve_northstar_product_specification,
    )

    org_id, product_id, spec_id = uuid4(), uuid4(), uuid4()
    product = SimpleNamespace(id=product_id, product_code="NS-DARK-70")
    spec = SimpleNamespace(id=spec_id)
    requirement = SimpleNamespace(requirement_code="MOISTURE")

    class FakeScalars:
        def __init__(self, rows):
            self.rows = rows

        def all(self):
            return self.rows

    class FakeDB:
        def __init__(self):
            self.scalars_calls = 0

        def scalar(self, statement):
            return product

        def scalars(self, statement):
            self.scalars_calls += 1
            return FakeScalars([spec] if self.scalars_calls == 1 else [requirement])

    resolved = resolve_northstar_product_specification(
        FakeDB(),
        organization_id=org_id,
        product_code="NS-DARK-70",
        effective_on=date(2026, 2, 10),
    )

    assert resolved.specification is spec
    assert resolved.requirements == (requirement,)
    assert resolved.product_code == "NS-DARK-70"
    assert resolved.resolution_level == "NORTHSTAR_PRODUCT"
    assert resolved.fallback_required
