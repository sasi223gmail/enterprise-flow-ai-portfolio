# Contributing to EnterpriseFlow AI

Thank you for your interest in contributing.

EnterpriseFlow AI is an actively developed portfolio project focused on enterprise application engineering, manufacturing workflows, governed AI, and enterprise integration. Contributions are welcome through focused GitHub pull requests.

## Before starting

1. Read the [README](README.md) and [Third-Party Developer Quick Start](docs/developer/development/third-party-developer-quickstart.md).
2. Review the [architecture overview](docs/developer/architecture/README.md).
3. Search existing issues and pull requests to avoid duplicating work.
4. For substantial changes, open an issue first to discuss scope and acceptance criteria.

## Contribution workflow

1. Fork `sasi223gmail/enterprise-flow-ai-portfolio`.
2. Clone your fork and add the upstream repository as `upstream`.
3. Update your local `main` from upstream before creating a branch.
4. Create a focused branch, for example `feature/quality-evidence-filter`.
5. Implement the change with tests and documentation.
6. Run the relevant checks described below.
7. Push your branch to your fork and open a pull request targeting the upstream `main` branch.

Keep pull requests focused. Explain the business problem, design choice, affected APIs/data models, authorization implications, migration impact, tests executed, and known limitations.

## Engineering expectations

- Preserve tenant and facility isolation; derive organization and actor context from the authenticated principal.
- Enforce authorization at application boundaries. Do not rely on frontend-only checks.
- Do not give an LLM unrestricted database access.
- Keep business-critical state transitions deterministic and enforce them in application services.
- Preserve human approval for consequential quality decisions. AI agents must not bypass approval, release holds, or grant permissions.
- Ground generated answers in authorized evidence; preserve citations and abstain when evidence is insufficient.
- Add tests for success, authorization denial, cross-tenant/facility boundaries, invalid state transitions, and failure paths as applicable.
- Document new configuration, API behavior, data lifecycle, and operational requirements.
- Do not introduce schema changes or migrations without explaining the need and compatibility impact.

## Validation

Backend:

```bash
cd backend
uv sync --dev
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Frontend:

```bash
cd frontend
npm ci
npm run test
npm run lint
npm run build
```

PostgreSQL integration tests require a dedicated test database. Follow the developer documentation and confirm the configured database target before running them. Never run tests against production or shared data.

## Security and sensitive data

Never commit secrets, credentials, tokens, private keys, personal data, confidential employer/customer information, or production records. Use synthetic data. Keep local environment files out of version control.

Do not weaken authentication, authorization, tenant isolation, audit logging, document governance, or human approval controls to make tests pass.

If you discover a security vulnerability, contact the repository owner privately rather than opening a public issue with exploit details.

## Review and acceptance

Submitting a pull request does not guarantee acceptance. The maintainer reviews scope, architecture, security, tests, documentation, and alignment with project priorities before merging.
