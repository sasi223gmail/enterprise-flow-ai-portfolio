# Third-Party Developer Quick Start

This guide helps an independent developer evaluate, clone, configure, and extend the public EnterpriseFlow AI repository.

- Repository: https://github.com/sasi223gmail/enterprise-flow-ai-portfolio
- Default branch: `main`
- License: MIT — see [LICENSE](../../LICENSE)
- Project status: actively developed portfolio application; not a hosted production service.

## 1. What you are getting

EnterpriseFlow AI is a modular enterprise application portfolio combining manufacturing quality workflows, customer-aware quality specifications, governed retrieval-augmented generation (RAG), and AI-assisted investigation.

The current implementation includes:

- Python 3.12 and FastAPI backend.
- React, TypeScript, and Vite frontend.
- PostgreSQL 18 with pgvector.
- Provider-neutral AI gateway with a Gemini adapter.
- Gemini text generation and embedding configuration.
- Microsoft Entra ID OIDC authentication with backend-managed sessions.
- Organization- and facility-aware authorization.
- MQT quality sample/batch investigation and a standalone Quality Team Agent workspace.
- Customer-specific specification resolution and governed quality-document retrieval.

The broader agentic enterprise platform, additional business domains, and autonomous multi-agent workflows are evolving capabilities. Do not assume every roadmap item is implemented.

## 2. Prerequisites

Install the following on Windows 11 with WSL2/Ubuntu 24.04, or an equivalent Linux environment:

- Git
- Docker Engine and Docker Compose v2
- Python 3.12
- uv
- Node.js 22 LTS and npm
- OpenSSL

A Gemini API key is needed to exercise Gemini-backed generation and embeddings. A Microsoft Entra app registration is needed to exercise the complete sign-in flow.

## 3. Clone the main branch

```bash
git clone https://github.com/sasi223gmail/enterprise-flow-ai-portfolio.git
cd enterprise-flow-ai-portfolio
git switch main
git pull --ff-only origin main
```

For subsequent updates:

```bash
git pull --ff-only origin main
```

## 4. Configure a local environment

The application uses a root-level `.env` file for local configuration. Create your own local file and keep it out of Git.

First verify that Git ignores it:

```bash
git check-ignore .env
```

Generate independent local database passwords and an OIDC encryption key using a trusted local method. Never reuse production credentials or commit secrets.

Configure the local settings required by [Local Development Environment Setup](local-environment-setup.md), including:

- PostgreSQL administrator, application-role, and migration-role credentials.
- Database host/port and database names.
- Gemini API key if you intend to run AI-backed features.
- Microsoft Entra tenant/app registration settings if you intend to test sign-in.
- OIDC encryption key.

The application defaults to Gemini text generation with `gemini-3.5-flash-lite` and Gemini embeddings with `gemini-embedding-2` at 768 dimensions. The provider and model settings are configurable. Keep all secrets in your local environment only.

## 5. Start PostgreSQL

From the repository root, after configuring the local environment:

```bash
docker compose config --quiet
docker compose up -d
docker compose ps
```

Wait until the PostgreSQL service reports healthy. The development database is exposed locally on port 5433 and uses a persistent Docker volume.

Do not remove the volume or run destructive database commands to troubleshoot. Do not point this project at a production or shared database.

## 6. Install backend dependencies

```bash
cd backend
uv sync --dev
```

Start the API:

```bash
uv run uvicorn enterprise_flow_ai_api.main:app --reload
```

In a second terminal, verify service liveness and database readiness:

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/health/ready
```

OpenAPI documentation is available at http://localhost:8000/docs.

**Database schema note:** Starting PostgreSQL does not initialize the application's domain schemas. Review the migration and database-safety documentation before applying migrations. Do not generate, alter, or apply migrations against any shared or production database.

## 7. Install and start the frontend

In a separate terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. The Vite development server proxies API requests to the FastAPI service on port 8000.

## 8. Authentication and authorization expectations

A public clone does not grant access to the project owner's Microsoft Entra tenant, user accounts, organization memberships, roles, or database.

To test authenticated workflows, configure your own Entra app registration and use the documented identity-provisioning process to link a validated OIDC identity to an appropriately provisioned local application user and organization membership. Login alone does not automatically create an application user or grant permissions.

The frontend and API can be explored without treating authentication as configured. Protected business operations require the application's authorization context and data setup. Do not bypass authorization checks to make a demo work.

See [Frontend and Microsoft Entra Setup](frontend-setup.md) for the exact OIDC flow and configuration requirements.

## 9. Run automated checks

Backend tests:

```bash
cd backend
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Frontend tests, lint, and production build:

```bash
cd frontend
npm run test
npm run lint
npm run build
```

PostgreSQL integration tests are opt-in and require a dedicated test database. Follow the test-database instructions in the developer documentation before running them. Never run integration tests against a shared or production database.

Test results change as the repository evolves. Run the checks against the exact commit you are evaluating; historical counts in older project notes are not current guarantees.

## 10. Explore the code and extend it

Recommended reading order:

1. [Architecture overview](../architecture/README.md)
2. [Developer documentation index](../README.md)
3. [Human–AI engineering workflow](../collaboration/human-ai-engineering-workflow.md)
4. [Stage 9 implementation and validation guide](../releases/release-1-quality-disposition/stage-9-implementation-and-validation.md)
5. [Customer specifications and Quality Team Agent workspace](../releases/release-1-quality-disposition/stage-9-customer-specs-and-assistant-workspace.md)

Before changing a business workflow, identify its API boundary, authorization dependency, application service, data model, audit behavior, and relevant tests. Keep business-critical transitions deterministic and preserve human approval controls.

## 11. Contribute changes

The recommended contribution path is:

1. Fork the repository.
2. Create a focused feature branch from the latest `main`.
3. Make a small, scoped change.
4. Add or update tests and documentation.
5. Run the relevant backend/frontend checks.
6. Open a pull request against `sasi223gmail/enterprise-flow-ai-portfolio:main`.
7. Describe the business requirement, implementation, security implications, tests run, and any migration impact.

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for the contribution workflow.

## 12. Security and data boundaries

- Never commit `.env` files, API keys, client secrets, tokens, private keys, or generated credentials.
- Use synthetic development data only. Do not upload employer, customer, supplier, employee, or production records.
- Do not connect a local clone to a production database or a third-party tenant without explicit authorization.
- Do not disable authentication, tenant isolation, facility authorization, audit behavior, or approval controls to simplify testing.
- Review migrations carefully. Do not run destructive database commands or remove persistent volumes unless you intentionally own and understand the data-loss impact.
- Report suspected vulnerabilities privately to the repository owner rather than publishing exploit details in an issue.

## 13. License and support

The repository is distributed under the MIT License. Review the [LICENSE](../../LICENSE) file before redistributing code.

This is an independently developed portfolio project. There is no hosted public demo, managed developer environment, service-level agreement, or guaranteed support. Issues and pull requests are welcome, but contribution acceptance and project direction remain with the maintainer.
