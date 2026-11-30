"""Tests for Microsoft Entra OIDC discovery, token exchange, and validation."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest

from enterprise_flow_ai_api.core.crypto import hash_token
from enterprise_flow_ai_api.services.identity import entra_oidc_service as service


@pytest.fixture
def settings():
    mock = MagicMock()
    mock.entra_tenant_id = "tenant-123"
    mock.entra_client_id = "client-123"
    mock.entra_client_secret.get_secret_value.return_value = "test-secret"
    mock.entra_redirect_uri = "http://localhost:8000/api/v1/auth/callback"
    mock.entra_scopes = "openid profile email"
    return mock


@pytest.fixture
def discovery_metadata():
    return {
        "issuer": "https://login.microsoftonline.com/tenant-123/v2.0",
        "jwks_uri": (
            "https://login.microsoftonline.com/tenant-123/discovery/v2.0/keys"
        ),
        "token_endpoint": (
            "https://login.microsoftonline.com/tenant-123/oauth2/v2.0/token"
        ),
    }


def mock_response(json_data, status_code=200):
    response = MagicMock()
    response.json.return_value = json_data
    response.raise_for_status.return_value = None
    response.status_code = status_code
    return response


class FakeHTTPClient:
    """Mock HTTP client supporting context-manager usage."""

    def __init__(self, *, get_response=None, post_response=None):
        self.get = MagicMock(return_value=get_response)
        self.post = MagicMock(return_value=post_response)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


# ---------------------------------------------------------------------------
# Discovery document tests
# ---------------------------------------------------------------------------


def test_discovery_document_returns_valid_metadata(settings, discovery_metadata):
    client = FakeHTTPClient(get_response=mock_response(discovery_metadata))

    with (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(service.httpx, "Client", return_value=client),
    ):
        result = service._get_discovery_document()

    assert result == discovery_metadata
    client.get.assert_called_once()


@pytest.mark.parametrize(
    "metadata",
    [
        [],
        None,
        {"issuer": "https://attacker.example"},
        {
            "issuer": "https://login.microsoftonline.com/tenant-123/v2.0",
            "jwks_uri": "http://login.microsoftonline.com/keys",
            "token_endpoint": "https://login.microsoftonline.com/token",
        },
        {
            "issuer": "https://login.microsoftonline.com/tenant-123/v2.0",
            "jwks_uri": 123,
            "token_endpoint": "https://login.microsoftonline.com/token",
        },
        {
            "issuer": "https://login.microsoftonline.com/tenant-123/v2.0",
            "jwks_uri": "https://login.microsoftonline.com/keys",
            "token_endpoint": None,
        },
    ],
)
def test_discovery_document_rejects_invalid_metadata(settings, metadata):
    client = FakeHTTPClient(get_response=mock_response(metadata))

    with (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(service.httpx, "Client", return_value=client),
        pytest.raises(service.EntraOIDCError),
    ):
        service._get_discovery_document()


def test_discovery_document_rejects_missing_tenant(settings):
    settings.entra_tenant_id = ""

    with (
        patch.object(service, "get_settings", return_value=settings),
        pytest.raises(service.EntraOIDCError),
    ):
        service._get_discovery_document()


def test_discovery_document_rejects_http_failure(settings):
    client = FakeHTTPClient()
    client.get.side_effect = httpx.ConnectError("connection failed")

    with (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(service.httpx, "Client", return_value=client),
        pytest.raises(service.EntraOIDCError),
    ):
        service._get_discovery_document()


# ---------------------------------------------------------------------------
# Authorization-code exchange tests
# ---------------------------------------------------------------------------


def test_exchange_authorization_code_sends_pkce_and_client_credentials(
    settings, discovery_metadata
):
    token_response = {
        "access_token": "access-token",
        "id_token": "signed-id-token",
        "token_type": "Bearer",
    }

    client = FakeHTTPClient(post_response=mock_response(token_response))

    with (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(
            service,
            "_get_discovery_document",
            return_value=discovery_metadata,
        ),
        patch.object(service.httpx, "Client", return_value=client),
    ):
        result = service.exchange_authorization_code(
            code="authorization-code",
            pkce_verifier="original-pkce-verifier",
        )

    assert result == token_response

    request = client.post.call_args
    assert request.args[0] == discovery_metadata["token_endpoint"]

    payload = request.kwargs["data"]
    assert payload["grant_type"] == "authorization_code"
    assert payload["code"] == "authorization-code"
    assert payload["code_verifier"] == "original-pkce-verifier"
    assert payload["client_id"] == "client-123"
    assert payload["client_secret"] == "test-secret"
    assert payload["redirect_uri"] == settings.entra_redirect_uri
    assert payload["scope"] == settings.entra_scopes


@pytest.mark.parametrize(
    ("code", "verifier"),
    [
        ("", "valid-verifier"),
        ("valid-code", ""),
    ],
)
def test_exchange_authorization_code_rejects_missing_inputs(settings, code, verifier):
    with (
        patch.object(service, "get_settings", return_value=settings),
        pytest.raises(service.EntraOIDCError),
    ):
        service.exchange_authorization_code(
            code=code,
            pkce_verifier=verifier,
        )


def test_exchange_authorization_code_rejects_missing_id_token(
    settings, discovery_metadata
):
    client = FakeHTTPClient(
        post_response=mock_response({"access_token": "access-token"})
    )

    with (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(
            service,
            "_get_discovery_document",
            return_value=discovery_metadata,
        ),
        patch.object(service.httpx, "Client", return_value=client),
        pytest.raises(service.EntraOIDCError),
    ):
        service.exchange_authorization_code(
            code="authorization-code",
            pkce_verifier="valid-verifier",
        )


def test_exchange_authorization_code_rejects_http_failure(settings, discovery_metadata):
    client = FakeHTTPClient()
    client.post.side_effect = httpx.ConnectError("connection failed")

    with (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(
            service,
            "_get_discovery_document",
            return_value=discovery_metadata,
        ),
        patch.object(service.httpx, "Client", return_value=client),
        pytest.raises(service.EntraOIDCError),
    ):
        service.exchange_authorization_code(
            code="authorization-code",
            pkce_verifier="valid-verifier",
        )


# ---------------------------------------------------------------------------
# ID-token validation tests
# ---------------------------------------------------------------------------


def make_valid_claims(discovery_metadata):
    return {
        "iss": discovery_metadata["issuer"],
        "aud": "client-123",
        "exp": 2_000_000_000,
        "iat": 1_900_000_000,
        "sub": "entra-subject-123",
        "nonce": "original-nonce",
    }


def setup_token_validation_mocks(
    settings,
    discovery_metadata,
    claims,
):
    client = FakeHTTPClient(get_response=mock_response({"keys": [{"kid": "test-key"}]}))

    decoded_token = SimpleNamespace(claims=claims)

    patches = (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(
            service,
            "_get_discovery_document",
            return_value=discovery_metadata,
        ),
        patch.object(service.httpx, "Client", return_value=client),
        patch.object(service.KeySet, "import_key_set"),
        patch.object(
            service.jwt,
            "decode",
            return_value=decoded_token,
        ),
        patch.object(service, "JWTClaimsRegistry"),
    )

    return client, decoded_token, patches


def test_validate_id_token_accepts_valid_signature_and_nonce(
    settings, discovery_metadata
):
    claims = make_valid_claims(discovery_metadata)

    client, _, patches = setup_token_validation_mocks(
        settings,
        discovery_metadata,
        claims,
    )

    with (
        patches[0],
        patches[1],
        patches[2],
        patches[3],
        patches[4] as decode,
        patches[5] as registry,
    ):
        result = service.validate_id_token(
            id_token="signed-id-token",
            expected_nonce_hash=hash_token("original-nonce"),
        )

    assert result["sub"] == "entra-subject-123"
    assert result["nonce"] == "original-nonce"

    registry.assert_called_once()
    registry.return_value.validate.assert_called_once_with(claims)

    decode.assert_called_once()
    assert decode.call_args.kwargs["algorithms"] == ["RS256"]
    client.get.assert_called_once()


def test_validate_id_token_rejects_nonce_mismatch(settings, discovery_metadata):
    claims = make_valid_claims(discovery_metadata)
    claims["nonce"] = "different-nonce"

    _, _, patches = setup_token_validation_mocks(
        settings,
        discovery_metadata,
        claims,
    )

    with (
        patches[0],
        patches[1],
        patches[2],
        patches[3],
        patches[4],
        patches[5],
        pytest.raises(service.EntraOIDCError),
    ):
        service.validate_id_token(
            id_token="signed-id-token",
            expected_nonce_hash=hash_token("original-nonce"),
        )


def test_validate_id_token_rejects_invalid_signature(settings, discovery_metadata):
    client = FakeHTTPClient(get_response=mock_response({"keys": [{"kid": "test-key"}]}))

    with (
        patch.object(service, "get_settings", return_value=settings),
        patch.object(
            service,
            "_get_discovery_document",
            return_value=discovery_metadata,
        ),
        patch.object(service.httpx, "Client", return_value=client),
        patch.object(service.KeySet, "import_key_set"),
        patch.object(
            service.jwt,
            "decode",
            side_effect=ValueError("invalid signature"),
        ),
        pytest.raises(service.EntraOIDCError),
    ):
        service.validate_id_token(
            id_token="invalid-token",
            expected_nonce_hash=hash_token("original-nonce"),
        )


@pytest.mark.parametrize(
    ("id_token", "nonce_hash"),
    [
        ("", "valid-hash"),
        ("signed-id-token", ""),
    ],
)
def test_validate_id_token_rejects_missing_inputs(settings, id_token, nonce_hash):
    with (
        patch.object(service, "get_settings", return_value=settings),
        pytest.raises(service.EntraOIDCError),
    ):
        service.validate_id_token(
            id_token=id_token,
            expected_nonce_hash=nonce_hash,
        )
