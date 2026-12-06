#!/usr/bin/env bash
set -euo pipefail

# Start the Stage 9 E2E API against the isolated test database.
# The normal .env DATABASE_NAME is intentionally overridden for this process.
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
cd "$BACKEND_ROOT"

# Read the configured test database name from the same Pydantic settings used by
# the application, then explicitly select it for the API process.
TEST_DATABASE_NAME="$(uv run python -c 'from enterprise_flow_ai_api.core.config import get_settings; s=get_settings(); assert s.database_testdb_name != s.database_name, "Primary and test database names must be distinct before override"; print(s.database_testdb_name)')"
if [[ -z "$TEST_DATABASE_NAME" ]]; then
  echo "ERROR: DATABASE_TESTDB_NAME is empty; refusing to start." >&2
  exit 1
fi

export DATABASE_NAME="$TEST_DATABASE_NAME"

uv run python - <<'PY'
from sqlalchemy import text

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.db.session import engine

settings = get_settings()
if settings.database_name != settings.database_testdb_name:
    raise SystemExit("ERROR: Stage 9 API is not targeting DATABASE_TESTDB_NAME.")
if settings.database_testdb_name == "enterpriseflow_portfolio_db":
    raise SystemExit("ERROR: The configured test database points at the portfolio database.")
if not settings.database_password.get_secret_value():
    raise SystemExit("ERROR: EF_APP_PASSWORD is required for the application database user.")

# Verify the live connection, not just the environment variable.
with engine.connect() as connection:
    actual_database, actual_user = connection.execute(
        text("SELECT current_database(), current_user")
    ).one()
    if actual_database != settings.database_testdb_name:
        raise SystemExit(
            f"ERROR: Connected to {actual_database!r}, not the configured test database."
        )
    if actual_user != settings.database_user:
        raise SystemExit(
            f"ERROR: Connected as {actual_user!r}, expected application user "
            f"{settings.database_user!r}."
        )

print(
    "Verified Stage 9 E2E API database connection: "
    f"database={actual_database}, user={actual_user}, "
    f"host={settings.database_host}, port={settings.database_port}"
)
engine.dispose()
PY

exec uv run uvicorn enterprise_flow_ai_api.main:app --host 127.0.0.1 --port 8000
