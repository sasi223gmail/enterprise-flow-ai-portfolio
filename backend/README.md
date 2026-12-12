# EnterpriseFlow AI Backend
### Enterprise application services and governed AI orchestration

The backend is the enterprise control plane for the portfolio's manufacturing quality workflow. It translates authenticated requests into authorized business operations, applies deterministic domain rules, coordinates bounded AI capabilities, and preserves workflow and evidence boundaries.

## Responsibilities

- Versioned REST API under /api/v1.
- Domain and application services for manufacturing quality workflows.
- PostgreSQL persistence through SQLAlchemy and Alembic.
- Microsoft Entra OIDC integration and backend-managed sessions.
- Tenant-, membership-, role-, permission-, and facility-aware authorization.
- Deterministic inspection, nonconformance, quality-hold, and disposition rules.
- Governed document retrieval and provider-neutral AI integration.
- Evidence validation, source provenance, audit behavior, and evaluation instrumentation.
- Technical and operational business-value aggregation.

The backend is a modular monolith. Business rules, identity context, authorization, and consequential workflow transitions remain in application services and API boundaries. The LLM receives bounded evidence and does not have unrestricted database access.

## FDE-relevant architecture

~~~mermaid
flowchart TB
    USER[Business user] --> UI[React experience]
    UI --> API[FastAPI routes]
    API --> ID[Entra principal and authorization]
    ID --> APP[Application services]
    APP --> DOMAIN[Deterministic quality rules]
    APP --> EVID[Operational evidence providers]
    APP --> DOC[Governed MQT retrieval]
    EVID --> ORCH[Unified Quality Team Agent orchestration]
    DOC --> ORCH
    ORCH --> GW[Provider-neutral AI gateway]
    GW --> GEM[Gemini adapter]
    ORCH --> VALID[Evidence and response validation]
    VALID --> UI
    APP --> DB[(PostgreSQL)]
    DOC --> VEC[(pgvector)]
    APP --> AUD[Audit and workflow records]
~~~

The request path demonstrates an FDE integration problem: connect an existing business workflow, identity model, operational records, governed documents, and an AI provider without allowing the model to bypass enterprise controls.

## Requirements

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL for database-backed workflows

## Setup

From this directory:

~~~bash
uv sync --dev
~~~

Create a local .env file at the repository root using the [local development guide](../docs/developer/development/local-environment-setup.md). Keep credentials and encryption keys out of source control. Use synthetic development data only.

## Run

~~~bash
uv run uvicorn enterprise_flow_ai_api.main:app --reload
~~~

- Health: http://127.0.0.1:8000/health
- Readiness: http://127.0.0.1:8000/health/ready
- OpenAPI: http://127.0.0.1:8000/docs

## Quality checks

~~~bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
~~~

Run database-backed integration tests only against the explicitly configured test database. Review and approve migrations before applying them to any persistent database.

## Business-value measurement services

Two offline services keep technical evaluation and operational impact distinct:

- quality_business_metrics.py aggregates sanitized evaluation-run measurements such as latency, retrieval, evidence coverage, citation validity, pass rate, and provider outcomes.
- quality_business_impact.py aggregates per-investigation workflow observations such as manual/assisted preparation time, evidence completeness, escalation, acceptance, and optional cost inputs.

The report CLIs are documented in [Business Value Measurement](../docs/developer/releases/release-1-quality-disposition/business-value-measurement.md). The services do not imply customer ROI and do not persist analytics or call operational databases as part of offline aggregation.

## Related documentation

- [Release 1 business solution](../docs/developer/releases/release-1-quality-disposition/README.md)
- [Unified Quality Team Agent architecture](../docs/developer/releases/release-1-quality-disposition/quality-team-agent-orchestration-architecture.md)
- [Business Value Measurement](../docs/developer/releases/release-1-quality-disposition/business-value-measurement.md)
- [System architecture](../docs/developer/architecture/README.md)
- [Local development and database setup](../docs/developer/development/local-environment-setup.md)
- [Human–AI engineering workflow](../docs/developer/collaboration/human-ai-engineering-workflow.md)
