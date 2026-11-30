"""Tests for authenticated API route dependencies."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from enterprise_flow_ai_api.api import dependencies


@pytest.fixture
def authenticated_context(monkeypatch):
    user_id = uuid4()
    csrf_token = "valid-csrf-token"

    session = SimpleNamespace(
        user_id=user_id,
        csrf_token_hash="stored-csrf-token-hash",
    )
    user = SimpleNamespace(id=user_id, status="ACTIVE")
    membership = SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        organization_id=uuid4(),
        status="ACTIVE",
    )
    organization = SimpleNamespace(
        id=membership.organization_id,
        status="ACTIVE",
    )

    db = MagicMock()
    db.get.return_value = user
    db.execute.return_value.all.return_value = [(user, membership, organization)]

    request = SimpleNamespace(
        method="POST",
        cookies={
            "ef_session": "valid-session-token",
            "ef_csrf": csrf_token,
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    monkeypatch.setattr(
        dependencies,
        "validate_application_session",
        lambda db, *, session_id: session,
    )
    monkeypatch.setattr(
        dependencies,
        "verify_application_csrf_token",
        lambda session, *, csrf_token: csrf_token == "valid-csrf-token",
    )

    return SimpleNamespace(
        db=db,
        request=request,
        session=session,
        user=user,
        membership=membership,
        organization=organization,
    )


def test_current_principal_resolves_active_user_and_organization(
    authenticated_context,
):
    context = authenticated_context

    result = dependencies.get_current_principal(
        context.request,
        context.db,
    )

    assert result.session is context.session
    assert result.user is context.user
    assert result.membership is context.membership
    assert result.organization is context.organization

    context.db.commit.assert_called_once()
    context.db.rollback.assert_not_called()


def test_current_principal_allows_safe_method_without_csrf_token(
    authenticated_context,
):
    context = authenticated_context
    context.request.method = "GET"
    context.request.cookies.pop("ef_csrf")
    context.request.headers = {}

    result = dependencies.get_current_principal(
        context.request,
        context.db,
    )

    assert result.user is context.user
    context.db.commit.assert_called_once()
    context.db.rollback.assert_not_called()


@pytest.mark.parametrize(
    ("csrf_cookie", "csrf_header"),
    [
        (None, "valid-csrf-token"),
        ("valid-csrf-token", None),
        ("cookie-token", "header-token"),
    ],
    ids=["missing-cookie", "missing-header", "mismatched-tokens"],
)
def test_current_principal_rejects_missing_or_mismatched_csrf_tokens(
    authenticated_context,
    csrf_cookie,
    csrf_header,
):
    context = authenticated_context
    context.request.cookies["ef_csrf"] = csrf_cookie
    context.request.headers["X-CSRF-Token"] = csrf_header

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_principal(
            context.request,
            context.db,
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "CSRF validation failed."
    context.db.rollback.assert_called_once()
    context.db.commit.assert_not_called()


def test_current_principal_rejects_token_not_matching_session_hash(
    authenticated_context,
    monkeypatch,
):
    context = authenticated_context

    monkeypatch.setattr(
        dependencies,
        "verify_application_csrf_token",
        lambda session, *, csrf_token: False,
    )

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_principal(
            context.request,
            context.db,
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "CSRF validation failed."
    context.db.rollback.assert_called_once()
    context.db.commit.assert_not_called()


def test_current_principal_rejects_missing_session_cookie(
    authenticated_context,
):
    context = authenticated_context
    context.request.cookies = {}

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_principal(
            context.request,
            context.db,
        )

    assert exc_info.value.status_code == 401
    context.db.commit.assert_not_called()


def test_current_principal_rejects_invalid_session(
    authenticated_context,
    monkeypatch,
):
    context = authenticated_context

    def reject_session(db, *, session_id):
        raise dependencies.ApplicationSessionError()

    monkeypatch.setattr(
        dependencies,
        "validate_application_session",
        reject_session,
    )

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_principal(
            context.request,
            context.db,
        )

    assert exc_info.value.status_code == 401
    context.db.rollback.assert_called_once()
    context.db.commit.assert_not_called()


def test_current_principal_rejects_inactive_user(
    authenticated_context,
):
    context = authenticated_context
    context.user.status = "INACTIVE"

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_principal(
            context.request,
            context.db,
        )

    assert exc_info.value.status_code == 403
    context.db.rollback.assert_called_once()
    context.db.commit.assert_not_called()


@pytest.mark.parametrize(
    "memberships",
    [
        [],
        [
            (SimpleNamespace(), SimpleNamespace(), SimpleNamespace()),
            (SimpleNamespace(), SimpleNamespace(), SimpleNamespace()),
        ],
    ],
    ids=["no-active-organization", "ambiguous-organizations"],
)
def test_current_principal_rejects_missing_or_ambiguous_organization(
    authenticated_context,
    memberships,
):
    context = authenticated_context
    context.db.execute.return_value.all.return_value = memberships

    with pytest.raises(HTTPException) as exc_info:
        dependencies.get_current_principal(
            context.request,
            context.db,
        )

    assert exc_info.value.status_code == 403
    context.db.rollback.assert_called_once()
    context.db.commit.assert_not_called()
