# EnterpriseFlow AI Backend

This directory contains the FastAPI backend for the EnterpriseFlow AI portfolio. It is part of the complete public source repository, alongside the frontend, database configuration, scripts, tests, and developer documentation.

## Backend responsibilities

- Versioned REST API under `/api/v1`.
- Application and domain services for enterprise workflows, including manufacturing quality.
- PostgreSQL persistence through SQLAlchemy and Alembic.
- Authentication and authorization integration, including Microsoft Entra OIDC.
- Controlled AI provider integration through the application AI gateway.
- Health and database-readiness endpoints.

The backend is organized as a modular monolith. Business rules and authorization remain in application services and API boundaries; the LLM is not given unrestricted database access.

## Requirements

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL for database-backed workflows

## Setup

From this directory:

```bash
uv sync --dev
```

Create a local `.env` file at the repository root using the configuration guidance in the [local development guide](../docs/developer/development/local-environment-setup.md). Keep credentials and encryption keys out of source control. Use synthetic development data only.

## Run

```bash
uv run uvicorn enterprise_flow_ai_api.main:app --reload
```

- Health: http://127.0.0.1:8000/health
- Readiness: http://127.0.0.1:8000/health/ready
- OpenAPI: http://127.0.0.1:8000/docs

## Quality checks

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Run database-backed integration tests only against the explicitly configured test database. Review and approve migrations before applying them to any persistent database.

## Related documentation

- [Architecture and implementation boundary](../docs/developer/architecture/README.md)
- [Local development and database setup](../docs/developer/development/local-environment-setup.md)
- [Human–AI collaboration workflow](../docs/developer/collaboration/human-ai-engineering-workflow.md)

The detailed design and engineering documentation is intentionally published in `docs/developer/` as part of this repository. Public visibility does not make credentials, private keys, production data, or third-party confidential material appropriate for source control.
