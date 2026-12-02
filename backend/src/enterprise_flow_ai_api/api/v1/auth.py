from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.api.dependencies import (
    AuthenticatedPrincipal,
    get_current_principal,
)
from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.user import User
from enterprise_flow_ai_api.models.identity.user_identity_link import UserIdentityLink
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.identity.application_session_service import (
    create_application_session,
    revoke_application_session,
)
from enterprise_flow_ai_api.services.identity.entra_oidc_service import (
    EntraOIDCError,
    exchange_authorization_code,
    validate_id_token,
)
from enterprise_flow_ai_api.services.identity.oidc_transaction_service import (
    OIDCTransactionValidationError,
    consume_login_transaction,
    create_login_transaction,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

BROWSER_COOKIE_NAME = "ef_oidc_browser"
SESSION_COOKIE_NAME = "ef_session"
CSRF_COOKIE_NAME = "ef_csrf"


class LocalIdentityError(ValueError):
    """Raised when a validated provider identity has no unambiguous local access."""


def _resolve_local_identity(
    db: Session,
    *,
    issuer: str,
    subject: str,
) -> tuple[User, OrganizationMembership, Organization]:
    """Resolve an existing active user with exactly one active organization."""
    statement = (
        select(User, OrganizationMembership, Organization)
        .join(
            UserIdentityLink,
            UserIdentityLink.user_id == User.id,
        )
        .join(
            OrganizationMembership,
            OrganizationMembership.user_id == User.id,
        )
        .join(
            Organization,
            Organization.id == OrganizationMembership.organization_id,
        )
        .where(
            UserIdentityLink.issuer == issuer,
            UserIdentityLink.subject == subject,
            User.status == "ACTIVE",
            OrganizationMembership.status == "ACTIVE",
            Organization.status == "ACTIVE",
        )
    )

    matches = db.execute(statement).all()

    if len(matches) != 1:
        raise LocalIdentityError()

    return matches[0]


@router.get("/login", name="oidc_login")
def oidc_login(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Create an OIDC transaction and redirect to Microsoft Entra."""
    settings = get_settings()

    if not settings.entra_tenant_id or not settings.entra_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity provider is not configured.",
        )

    if not settings.oidc_encryption_key.get_secret_value():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity provider is not configured.",
        )

    browser_binding = request.cookies.get(BROWSER_COOKIE_NAME)

    try:
        transaction = create_login_transaction(
            db,
            browser_binding=browser_binding,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    authorization_url = (
        f"https://login.microsoftonline.com/"
        f"{settings.entra_tenant_id}/oauth2/v2.0/authorize"
    )

    parameters = {
        "client_id": settings.entra_client_id,
        "response_type": "code",
        "response_mode": "query",
        "redirect_uri": settings.entra_redirect_uri,
        "scope": settings.entra_scopes,
        "state": transaction.state,
        "nonce": transaction.nonce,
        "code_challenge": transaction.pkce_challenge,
        "code_challenge_method": "S256",
    }

    response = RedirectResponse(
        url=f"{authorization_url}?{urlencode(parameters)}",
        status_code=status.HTTP_302_FOUND,
    )

    response.set_cookie(
        key=BROWSER_COOKIE_NAME,
        value=transaction.browser_binding,
        max_age=600,
        httponly=True,
        secure=settings.environment != "development",
        samesite="lax",
        path="/api/v1/auth",
    )

    return response


@router.get("/callback", name="oidc_callback")
def oidc_callback(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Consume the OIDC response, establish local identity, and issue a session."""
    settings = get_settings()

    if not (
        settings.entra_tenant_id
        and settings.entra_client_id
        and settings.entra_client_secret.get_secret_value()
        and settings.oidc_encryption_key.get_secret_value()
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity provider is not configured.",
        )

    browser_binding = request.cookies.get(BROWSER_COOKIE_NAME)

    if not state or not browser_binding:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication could not be completed.",
        )

    # Consume and commit the transaction before making outbound HTTP calls.
    # This prevents a callback from being replayed while token exchange runs.
    try:
        consumed = consume_login_transaction(
            db,
            state=state,
            browser_binding=browser_binding,
        )
        db.commit()
    except OIDCTransactionValidationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication could not be completed.",
        ) from exc
    except Exception:
        db.rollback()
        raise

    # Provider-denied or malformed callbacks still consume their transaction.
    if error or not code:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication could not be completed.",
        )

    try:
        tokens = exchange_authorization_code(
            code=code,
            pkce_verifier=consumed.pkce_verifier,
        )
        claims = validate_id_token(
            id_token=tokens["id_token"],
            expected_nonce_hash=consumed.nonce_hash,
        )
    except (EntraOIDCError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication could not be completed.",
        ) from exc

    issuer = claims.get("iss")
    subject = claims.get("sub")

    if not isinstance(issuer, str) or not isinstance(subject, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication could not be completed.",
        )

    try:
        user, _membership, _organization = _resolve_local_identity(
            db,
            issuer=issuer,
            subject=subject,
        )
    except LocalIdentityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active EnterpriseFlow access is configured for this account.",
        ) from exc
    except Exception:
        db.rollback()
        raise

    try:
        # Revoke any existing browser session before issuing a fresh credential.
        # Both operations commit together, so a failure rolls back the rotation.
        existing_session_id = request.cookies.get(SESSION_COOKIE_NAME)
        if existing_session_id:
            revoke_application_session(
                db,
                session_id=existing_session_id,
                reason="reauthentication",
            )

        application_session = create_application_session(
            db,
            user_id=user.id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    response = RedirectResponse(
        url=settings.frontend_app_url,
        status_code=status.HTTP_303_SEE_OTHER,
    )
    secure_cookie = settings.environment != "development"
    session_max_age = settings.session_absolute_timeout_hours * 60 * 60

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=application_session.session_id,
        max_age=session_max_age,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        path="/api/v1",
    )

    # Frontend reads this value and echoes it in X-CSRF-Token.
    # The database stores only its hash.
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=application_session.csrf_token,
        max_age=session_max_age,
        httponly=False,
        secure=secure_cookie,
        samesite="lax",
        path="/",
    )

    response.delete_cookie(
        key=BROWSER_COOKIE_NAME,
        path="/api/v1/auth",
        secure=secure_cookie,
        httponly=True,
        samesite="lax",
    )

    return response


@router.get("/session", name="get_session")
def get_session(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(get_current_principal),
    ],
) -> dict:
    """Return safe display information for the authenticated browser session."""
    return {
        "authenticated": True,
        "user": {
            "display_name": principal.user.display_name,
            "email": principal.user.email,
        },
        "organization": {
            "code": principal.organization.code,
            "name": principal.organization.name,
        },
    }
