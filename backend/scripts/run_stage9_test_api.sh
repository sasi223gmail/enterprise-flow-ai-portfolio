#!/usr/bin/env bash
set -euo pipefail

# Start the Stage 9 E2E API against the isolated test database.
# The normal .env DATABASE_NAME is intentionally overridden for this process.
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
cd "$BACKEND_ROOT"

# Read the configured test database name from the same Pydantic settings used by
# the application, then explicitly select it for the API process.
TEST_DATABASE_NAME="$(uv run python -c 'from enterprise_flow_ai_api.core.config import get_settings; print(get_settings().database_testdb_name)')"
if [[ -z "$TEST_DATABASE_NAME" ]]; then
  echo "ERROR: DATABASE_TESTDB_NAME is empty; refusing to start." >&2
  exit 1
fi

export DATABASE_NAME="$TEST_DATABASE_NAME"

uv run python - <<'PY'
from enterprise_flow_ai_api.core.config import get_settings

settings = get_settings()
if settings.database_name != settings.database_testdb_name:
    raise SystemExit("ERROR: Stage 9 API is not targeting DATABASE_TESTDB_NAME.")
if settings.database_name == "enterpriseflow_portfolio_db":
    raise SystemExit("ERROR: Refusing to start Stage 9 E2E API against the portfolio database.")
if not settings.database_password.get_secret_value():
    raise SystemExit("ERROR: EF_APP_PASSWORD is required for the application database user.")

print(
    "Starting Stage 9 E2E API with "
    f"database={settings.database_name}, "
    f"host={settings.database_host}, port={settings.database_port}, "
    f"user={settings.database_user}"
)
PY

exec uv run uvicorn enterprise_flow_ai_api.main:app --host 127.0.0.1 --port 8000
