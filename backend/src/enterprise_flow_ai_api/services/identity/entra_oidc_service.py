"""Microsoft Entra OIDC discovery, token exchange, and ID-token validation."""

from typing import Any

import httpx
from joserfc import jwt
from joserfc.jwk import KeySet
from joserfc.jwt import JWTClaimsRegistry

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.core.crypto import verify_token_hash


class EntraOIDCError(ValueError):
    """Raised when Entra token exchange or validation fails."""

    def __init__(self) -> None:
        super().__init__("Identity provider authentication failed.")


def _get_discovery_document() -> dict[str, Any]:
    """Retrieve and validate tenant-specific OIDC metadata."""
    settings = get_settings()

    if not settings.entra_tenant_id:
        raise EntraOIDCError()

    discovery_url = (
        "https://login.microsoftonline.com/"
        f"{settings.entra_tenant_id}/v2.0/.well-known/openid-configuration"
    )

    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.get(discovery_url)
            response.raise_for_status()
            metadata = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise EntraOIDCError() from exc

    if not isinstance(metadata, dict):
        raise EntraOIDCError()

    expected_issuer = (
        f"https://login.microsoftonline.com/{settings.entra_tenant_id}/v2.0"
    )

    if metadata.get("issuer") != expected_issuer:
        raise EntraOIDCError()

    jwks_uri = metadata.get("jwks_uri")
    token_endpoint = metadata.get("token_endpoint")

    if not (
        isinstance(jwks_uri, str)
        and jwks_uri.startswith("https://login.microsoftonline.com/")
        and isinstance(token_endpoint, str)
        and token_endpoint.startswith("https://login.microsoftonline.com/")
    ):
        raise EntraOIDCError()

    return metadata


def exchange_authorization_code(
    *,
    code: str,
    pkce_verifier: str,
) -> dict[str, Any]:
    """Exchange an authorization code using its original PKCE verifier."""
    settings = get_settings()

    if not (
        code
        and pkce_verifier
        and settings.entra_client_id
        and settings.entra_client_secret.get_secret_value()
    ):
        raise EntraOIDCError()

    metadata = _get_discovery_document()

    payload = {
        "grant_type": "authorization_code",
        "client_id": settings.entra_client_id,
        "client_secret": settings.entra_client_secret.get_secret_value(),
        "code": code,
        "redirect_uri": settings.entra_redirect_uri,
        "code_verifier": pkce_verifier,
        "scope": settings.entra_scopes,
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.post(
                metadata["token_endpoint"],
                data=payload,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            tokens = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise EntraOIDCError() from exc

    if not isinstance(tokens, dict) or not tokens.get("id_token"):
        raise EntraOIDCError()

    return tokens


def validate_id_token(
    *,
    id_token: str,
    expected_nonce_hash: str,
) -> dict[str, Any]:
    """Verify the Entra ID-token signature and required OIDC claims."""
    settings = get_settings()

    if not id_token or not expected_nonce_hash or not settings.entra_client_id:
        raise EntraOIDCError()

    metadata = _get_discovery_document()

    try:
        with httpx.Client(timeout=10.0) as client:
            response = client.get(metadata["jwks_uri"])
            response.raise_for_status()
            jwks = response.json()

        key_set = KeySet.import_key_set(jwks)

        # Pin the accepted signing algorithm. Do not trust the token's
        # unverified header to choose an algorithm.
        token = jwt.decode(
            id_token,
            key_set,
            algorithms=["RS256"],
        )

        claims = token.claims

        # joserfc separates JWT signature verification from claim validation.
        claims_registry = JWTClaimsRegistry(
            leeway=60,
            iss={
                "essential": True,
                "value": metadata["issuer"],
            },
            aud={
                "essential": True,
                "value": settings.entra_client_id,
            },
            exp={"essential": True},
            iat={"essential": True},
            sub={"essential": True},
            nonce={"essential": True},
        )
        claims_registry.validate(claims)

        nonce = claims.get("nonce")
        if not isinstance(nonce, str) or not verify_token_hash(
            nonce, expected_nonce_hash
        ):
            raise EntraOIDCError()

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject:
            raise EntraOIDCError()

        return dict(claims)

    except EntraOIDCError:
        raise
    except Exception as exc:
        raise EntraOIDCError() from exc
