"""Unit tests for transaction-local tenant context propagation."""

from unittest.mock import Mock
from uuid import uuid4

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
