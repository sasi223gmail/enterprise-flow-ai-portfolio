
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app


@pytest.fixture
def client():
    app.dependency_overrides.clear()

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_health_returns_healthy_without_database_dependency(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert "service" in response.json()
    assert "version" in response.json()


def test_readiness_returns_ready_when_database_is_available(client):
    db = Mock()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "available",
    }

    db.execute.assert_called_once()
    assert str(db.execute.call_args.args[0]) == "SELECT 1"


def test_readiness_returns_503_when_database_is_unavailable(client):
    db = Mock()
    db.execute.side_effect = OperationalError(
        "SELECT 1",
        {},
        Exception("connection refused"),
    )

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Database is unavailable.",
    }

    assert "connection refused" not in response.text
