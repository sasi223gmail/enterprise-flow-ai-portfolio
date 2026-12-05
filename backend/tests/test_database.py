from sqlalchemy import text

from enterprise_flow_ai_api.db.session import engine


def test_database_connection() -> None:
    with engine.connect() as connection:
        database = connection.execute(text("SELECT current_database()")).scalar_one()

        user = connection.execute(text("SELECT current_user")).scalar_one()

    assert database == "enterpriseflow_portfolio_db"
    assert user == "ef_portfolio_app_user"
