# EnterpriseFlow AI API

This directory contains the public backend foundation for the EnterpriseFlow AI portfolio demonstrations.

## Requirements

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL for database-backed workflows

## Setup

From this directory:

```bash
uv sync --dev
```

Create a local `.env` file at the repository root. Never commit credentials. Configure database connection settings and, when using authentication, Microsoft Entra application settings. Use synthetic development data only.

## Run

```bash
uv run uvicorn enterprise_flow_ai_api.main:app --reload
```

- Health: http://127.0.0.1:8000/health
- OpenAPI: http://127.0.0.1:8000/docs

## Quality checks

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## Portfolio boundary

This repository contains code selected for demonstrable portfolio releases; it is not a mirror of the private engineering repository. Internal design records, operational runbooks, local environment files, credentials, database state, and unfinished internal-only material are intentionally excluded.

The current import is a reusable platform/model foundation. Release 1's Quality Inspection application service, business APIs, user interface, retrieval-augmented generation workflow, and deployment are separate implementation work. Do not treat the model foundation alone as an end-to-end working Quality Disposition application.
