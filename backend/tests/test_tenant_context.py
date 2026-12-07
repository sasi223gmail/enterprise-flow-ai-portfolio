"""Unit tests for transaction-local tenant context propagation."""

from unittest.mock import Mock
from uuid import uuid4

from enterprise_flow_ai_api.db.session import _apply_transaction_tenant_context
from enterprise_flow_ai_api.db.tenant_context import set_organization_context


def test_tenant_context_is_bound_to_the_sqlalchemy_session() -> None:
    db = Mock()
    db.info = {}
    organization_id = uuid4()

    set_organization_context(db, organization_id)

    assert db.info["organization_id"] == str(organization_id)
    db.execute.assert_called_once()
    statement, parameters = db.execute.call_args.args
    assert "set_config('app.organization_id'" in str(statement)
    assert parameters == {"organization_id": str(organization_id)}



def test_transaction_begin_hook_reapplies_tenant_context() -> None:
    db = Mock()
    db.info = {"organization_id": str(uuid4())}
    connection = Mock()

    _apply_transaction_tenant_context(db, Mock(), connection)

    connection.execute.assert_called_once()
    statement, parameters = connection.execute.call_args.args
    assert "set_config('app.organization_id'" in str(statement)
    assert parameters == {"organization_id": db.info["organization_id"]}


def test_transaction_begin_hook_does_not_set_missing_tenant() -> None:
    db = Mock()
    db.info = {}
    connection = Mock()

    _apply_transaction_tenant_context(db, Mock(), connection)

    connection.execute.assert_not_called()
