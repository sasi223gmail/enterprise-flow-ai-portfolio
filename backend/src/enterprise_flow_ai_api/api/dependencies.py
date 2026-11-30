"""Reusable dependencies for authenticated API routes."""

import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.identity.user import User
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.identity.application_session_service import (
    ApplicationSessionError,
    ValidatedApplicationSession,
    validate_application_session,
    verify_application_csrf_token,
)

SESSION_COOKIE_NAME = "ef_session"
CSRF_COOKIE_NAME = "ef_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """The authenticated user and their current, unambiguous tenant context."""

    session: ValidatedApplicationSession
    user: User
    membership: OrganizationMembership
    organization: Organization


def _enforce_csrf(
    request: Request,
    session: ValidatedApplicationSession,
) -> None:
    """Require a valid double-submit CSRF token for unsafe HTTP methods."""

    if request.method.upper() in SAFE_HTTP_METHODS:
        return

    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get(CSRF_HEADER_NAME)

    if (
        not csrf_cookie
        or not csrf_header
        or not secrets.compare_digest(csrf_cookie, csrf_header)
        or not verify_application_csrf_token(
            session,
            csrf_token=csrf_header,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )


def get_current_principal(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> AuthenticatedPrincipal:
    """Authenticate a browser session and resolve its active organization."""

    session_id = request.cookies.get(SESSION_COOKIE_NAME)

    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )

    try:
        validated_session = validate_application_session(
            db,
            session_id=session_id,
        )

        _enforce_csrf(request, validated_session)

        user = db.get(User, validated_session.user_id)

        if user is None or user.status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Active EnterpriseFlow user access is required.",
            )

        statement = (
            select(User, OrganizationMembership, Organization)
            .join(
                OrganizationMembership,
                OrganizationMembership.user_id == User.id,
            )
            .join(
                Organization,
                Organization.id == OrganizationMembership.organization_id,
            )
            .where(
                User.id == validated_session.user_id,
                User.status == "ACTIVE",
                OrganizationMembership.status == "ACTIVE",
                Organization.status == "ACTIVE",
            )
        )

        matches = db.execute(statement).all()

        if len(matches) != 1:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Exactly one active EnterpriseFlow organization "
                    "membership is required."
                ),
            )

        resolved_user, membership, organization = matches[0]

        # Persist the idle-timeout refresh only after all access checks succeed.
        db.commit()

        return AuthenticatedPrincipal(
            session=validated_session,
            user=resolved_user,
            membership=membership,
            organization=organization,
        )

    except ApplicationSessionError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        ) from exc
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
