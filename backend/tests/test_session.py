from unittest.mock import MagicMock

import enterprise_flow_ai_api.db.session as db_module
from sqlalchemy.orm import Session


def test_get_db_creates_and_closes_session(
    monkeypatch,
) -> None:
    mock_session = MagicMock(spec=Session)

    monkeypatch.setattr(
        db_module,
        "SessionLocal",
        lambda: mock_session,
    )

    db_generator = db_module.get_db()

    db = next(db_generator)

    assert db is mock_session

    db_generator.close()

    mock_session.close.assert_called_once()
