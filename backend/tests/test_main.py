from fastapi.testclient import TestClient

from enterprise_flow_ai_api.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "EnterpriseFlow AI API",
        "version": "0.1.0",
    }
