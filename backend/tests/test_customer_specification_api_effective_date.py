"""Regression tests for the customer specification resolver API."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from enterprise_flow_ai_api.api.dependencies import get_current_principal
from enterprise_flow_ai_api.api.v1 import customer_quality as api
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app


def test_specification_endpoint_passes_default_effective_date_to_resolver(monkeypatch):
    db = SimpleNamespace()
    principal = SimpleNamespace(organization=SimpleNamespace(id=uuid4()))
    resolved = SimpleNamespace(
        customer_code="MARS01",
        customer_name="Mars",
        product_code="NS-CHIPS",
        specification=None,
        requirements=(),
        resolution_level="NORTHSTAR_SOURCE_REQUIRED",
        fallback_required=True,
    )

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_principal] = lambda: principal
    resolver = Mock(return_value=resolved)
    monkeypatch.setattr(api, "require_permission", Mock())
    monkeypatch.setattr(api, "resolve_customer_specification", resolver)

    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/quality/customers/MARS01/products/NS-CHIPS/specification"
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["effective_on"] == date.today().isoformat()
    assert resolver.call_args.kwargs["effective_on"] == date.today()
