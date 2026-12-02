from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from enterprise_flow_ai_api.api.dependencies import get_current_principal
from enterprise_flow_ai_api.api.v1 import auth
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.main import app
from enterprise_flow_ai_api.services.identity.oidc_transaction_service import (
    OIDCTransactionValidationError,
)


@pytest.fixture
def client():
    fake_db = SimpleNamespace(
        commit=lambda: None,
        rollback=lambda: None,
    )

    def override_get_db():
        yield fake_db

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def configured_settings(monkeypatch):
    settings = SimpleNamespace(
        entra_tenant_id="test-tenant-id",
        entra_client_id="test-client-id",
        entra_client_secret=SecretStr("test-client-secret"),
        entra_redirect_uri="http://localhost:8000/api/v1/auth/callback",
        entra_scopes="openid profile email",
        frontend_app_url="http://localhost:5173/",
        oidc_encryption_key=SecretStr("test-encryption-key"),
        session_idle_timeout_minutes=15,
        session_absolute_timeout_hours=8,
        environment="development",
    )

    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    return settings


@pytest.fixture
def fake_transaction(monkeypatch):
    calls = []

    def create_transaction(db, *, browser_binding=None):
        calls.append(browser_binding)

        return SimpleNamespace(
            state="test-state",
            nonce="test-nonce",
            pkce_challenge="test-pkce-challenge",
            browser_binding=browser_binding or "generated-browser-binding",
        )

    monkeypatch.setattr(
        auth,
        "create_login_transaction",
        create_transaction,
    )

    return calls


@pytest.fixture
def fake_callback_services(monkeypatch):
    calls = {}
    user = SimpleNamespace(id=uuid4())

    def consume_transaction(db, *, state, browser_binding):
        calls["consume"] = {
            "state": state,
            "browser_binding": browser_binding,
        }
        return SimpleNamespace(
            nonce_hash="stored-nonce-hash",
            pkce_verifier="stored-pkce-verifier",
        )

    def exchange_code(*, code, pkce_verifier):
        calls["exchange"] = {
            "code": code,
            "pkce_verifier": pkce_verifier,
        }
        return {"id_token": "test-signed-id-token"}

    def validate_token(*, id_token, expected_nonce_hash):
        calls["validate"] = {
            "id_token": id_token,
            "expected_nonce_hash": expected_nonce_hash,
        }
        return {
            "iss": "https://login.microsoftonline.com/test-tenant-id/v2.0",
            "sub": "entra-subject-123",
        }

    def resolve_identity(db, *, issuer, subject):
        calls["resolve"] = {
            "issuer": issuer,
            "subject": subject,
        }
        return user, SimpleNamespace(), SimpleNamespace()

    def create_session(db, *, user_id):
        calls["create_session"] = {"user_id": user_id}
        return SimpleNamespace(
            session_id="opaque-session-credential",
            csrf_token="synchronizer-csrf-token",
        )

    monkeypatch.setattr(auth, "consume_login_transaction", consume_transaction)
    monkeypatch.setattr(auth, "exchange_authorization_code", exchange_code)
    monkeypatch.setattr(auth, "validate_id_token", validate_token)
    monkeypatch.setattr(auth, "_resolve_local_identity", resolve_identity)
    monkeypatch.setattr(auth, "create_application_session", create_session)

    calls["user"] = user
    return calls


def test_login_redirects_to_entra_with_pkce_parameters(
    client,
    configured_settings,
    fake_transaction,
):
    response = client.get(
        "/api/v1/auth/login",
        follow_redirects=False,
    )

    assert response.status_code == 302

    location = response.headers["location"]
    parsed_url = urlparse(location)
    parameters = parse_qs(parsed_url.query)

    assert parsed_url.scheme == "https"
    assert parsed_url.netloc == "login.microsoftonline.com"
    assert parsed_url.path == "/test-tenant-id/oauth2/v2.0/authorize"

    assert parameters["client_id"] == ["test-client-id"]
    assert parameters["response_type"] == ["code"]
    assert parameters["response_mode"] == ["query"]
    assert parameters["redirect_uri"] == [configured_settings.entra_redirect_uri]
    assert parameters["scope"] == ["openid profile email"]
    assert parameters["state"] == ["test-state"]
    assert parameters["nonce"] == ["test-nonce"]
    assert parameters["code_challenge"] == ["test-pkce-challenge"]
    assert parameters["code_challenge_method"] == ["S256"]

    assert fake_transaction == [None]


def test_login_sets_browser_binding_cookie(
    client,
    configured_settings,
    fake_transaction,
):
    response = client.get(
        "/api/v1/auth/login",
        follow_redirects=False,
    )

    cookie = response.headers["set-cookie"].lower()

    assert "ef_oidc_browser=generated-browser-binding" in cookie
    assert "httponly" in cookie
    assert "max-age=600" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/v1/auth" in cookie
    assert "secure" not in cookie


def test_login_reuses_existing_browser_binding(
    client,
    configured_settings,
    fake_transaction,
):
    client.cookies.set(
        "ef_oidc_browser",
        "existing-browser-binding",
    )

    response = client.get(
        "/api/v1/auth/login",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert fake_transaction == ["existing-browser-binding"]

    cookie = response.headers["set-cookie"]
    assert "ef_oidc_browser=existing-browser-binding" in cookie


@pytest.mark.parametrize(
    "missing_setting",
    [
        "entra_tenant_id",
        "entra_client_id",
        "oidc_encryption_key",
    ],
)
def test_login_returns_503_when_identity_configuration_is_incomplete(
    client,
    configured_settings,
    fake_transaction,
    missing_setting,
):
    if missing_setting == "oidc_encryption_key":
        setattr(configured_settings, missing_setting, SecretStr(""))
    else:
        setattr(configured_settings, missing_setting, "")

    response = client.get(
        "/api/v1/auth/login",
        follow_redirects=False,
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Identity provider is not configured."
    assert fake_transaction == []


def test_callback_creates_session_and_sets_security_cookies(
    client,
    configured_settings,
    fake_callback_services,
):
    client.cookies.set("ef_oidc_browser", "browser-binding-value")

    response = client.get(
        "/api/v1/auth/callback",
        params={"code": "authorization-code", "state": "callback-state"},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == configured_settings.frontend_app_url

    calls = fake_callback_services
    assert calls["consume"] == {
        "state": "callback-state",
        "browser_binding": "browser-binding-value",
    }
    assert calls["exchange"] == {
        "code": "authorization-code",
        "pkce_verifier": "stored-pkce-verifier",
    }
    assert calls["validate"] == {
        "id_token": "test-signed-id-token",
        "expected_nonce_hash": "stored-nonce-hash",
    }
    assert calls["resolve"] == {
        "issuer": "https://login.microsoftonline.com/test-tenant-id/v2.0",
        "subject": "entra-subject-123",
    }
    assert calls["create_session"]["user_id"] == calls["user"].id

    cookies = "\n".join(response.headers.get_list("set-cookie")).lower()

    assert "ef_session=opaque-session-credential" in cookies
    assert "httponly" in cookies
    assert "ef_csrf=synchronizer-csrf-token" in cookies
    assert "path=/" in cookies
    assert "ef_oidc_browser=" in cookies
    assert "max-age=0" in cookies


def test_callback_rejects_missing_browser_binding(
    client,
    configured_settings,
    fake_callback_services,
):
    response = client.get(
        "/api/v1/auth/callback",
        params={"code": "authorization-code", "state": "callback-state"},
        follow_redirects=False,
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication could not be completed."
    assert "consume" not in fake_callback_services


def test_callback_consumes_transaction_when_provider_denies_login(
    client,
    configured_settings,
    fake_callback_services,
):
    client.cookies.set("ef_oidc_browser", "browser-binding-value")

    response = client.get(
        "/api/v1/auth/callback",
        params={
            "error": "access_denied",
            "state": "callback-state",
        },
        follow_redirects=False,
    )

    assert response.status_code == 401
    assert "consume" in fake_callback_services
    assert "exchange" not in fake_callback_services
    assert "create_session" not in fake_callback_services


def test_callback_rejects_identity_without_active_local_access(
    client,
    configured_settings,
    fake_callback_services,
    monkeypatch,
):
    def reject_identity(db, *, issuer, subject):
        raise auth.LocalIdentityError()

    monkeypatch.setattr(auth, "_resolve_local_identity", reject_identity)
    client.cookies.set("ef_oidc_browser", "browser-binding-value")

    response = client.get(
        "/api/v1/auth/callback",
        params={"code": "authorization-code", "state": "callback-state"},
        follow_redirects=False,
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "No active EnterpriseFlow access is configured for this account."
    )
    assert "create_session" not in fake_callback_services


def test_callback_rejects_invalid_or_replayed_transaction(
    client,
    configured_settings,
    monkeypatch,
):
    def reject_transaction(db, *, state, browser_binding):
        raise OIDCTransactionValidationError()

    monkeypatch.setattr(
        auth,
        "consume_login_transaction",
        reject_transaction,
    )
    client.cookies.set("ef_oidc_browser", "browser-binding-value")

    response = client.get(
        "/api/v1/auth/callback",
        params={"code": "authorization-code", "state": "replayed-state"},
        follow_redirects=False,
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication could not be completed."


def test_session_returns_authenticated_user_and_organization(
    client,
):
    principal = SimpleNamespace(
        user=SimpleNamespace(
            display_name="Northstar Quality Viewer",
            email="quality.viewer@example.com",
        ),
        organization=SimpleNamespace(
            code="NORTHSTAR",
            name="Northstar Chocolate Manufacturing Group",
        ),
    )

    app.dependency_overrides[get_current_principal] = lambda: principal

    response = client.get("/api/v1/auth/session")

    assert response.status_code == 200
    assert response.json() == {
        "authenticated": True,
        "user": {
            "display_name": "Northstar Quality Viewer",
            "email": "quality.viewer@example.com",
        },
        "organization": {
            "code": "NORTHSTAR",
            "name": "Northstar Chocolate Manufacturing Group",
        },
    }


def test_session_rejects_unauthenticated_browser(client):
    response = client.get("/api/v1/auth/session")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication is required."
