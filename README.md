# EnterpriseFlow AI

**An AI-assisted enterprise application portfolio for manufacturing quality and business operations.**

EnterpriseFlow AI demonstrates how enterprise software engineering, controlled workflows, and AI capabilities can be combined to address operational business problems. The repository contains the application source code and its supporting engineering documentation.

The project is developed as a human-led, AI-assisted engineering effort. Business requirements, architecture choices, scope, and acceptance decisions remain human-owned. AI is used as an engineering collaborator for exploration, implementation assistance, test development, debugging, and documentation; its output is reviewed and verified before adoption.

## Project at a glance

| Area | Current direction |
|---|---|
| Architecture | Modular monolith |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Data | PostgreSQL |
| Frontend | React, TypeScript, Vite |
| Identity | Microsoft Entra ID using backend-managed OIDC sessions |
| AI | Provider-neutral AI gateway with Gemini adapter; RAG and agent workflows are being developed |
| Local environment | Docker Compose |
| Cloud direction | Microsoft Azure |

## Release roadmap

| Release | Application | Business team | Status |
|---|---|---|---|
| 1 | AI-Assisted Manufacturing Quality Disposition | Quality | In development |
| 2 | AI-Assisted Corrective Action Management | Quality / Manufacturing | Planned |
| 3 | Material and Batch Genealogy Investigation | Quality / Production | Planned |
| 4 | Customer Payment Reconciliation | Finance | Planned |
| 5 | Document Processing and Approval | Operations / Finance | Planned |

## Release 1 — Manufacturing Quality Disposition

The first application focuses on helping manufacturing quality teams investigate sample and batch evidence and manage controlled disposition decisions.

### Implemented foundation

- Deterministic quality inspection and measurement processing.
- Nonconformance and quality-hold creation for failed measurements.
- Authenticated, tenant-aware and facility-aware quality APIs.
- Disposition proposal and assigned human approval/rejection workflows.
- Approval-controlled release of a quality hold for an approved RELEASE disposition.
- Sample Number investigation API with explicit evidence gaps.
- Read-only React Sample Investigation experience with backend-managed session integration.
- Provider-neutral AI gateway foundation with a Gemini adapter.

### Remaining Release 1 work

- Connect the Quality Team Assistant to authorized investigation tools.
- Implement document ingestion and quality-document RAG.
- Complete evidence-grounded AI investigation and evaluation.
- Complete operational observability, deployment, and an end-to-end demonstration.

AI is intended to assist investigation and recommend actions. Deterministic application rules and authorized human approval govern consequential actions; an AI model does not independently approve a disposition or release a quality hold.

[Release 1 implementation details](docs/developer/releases/release-1-quality-disposition/README.md)

## Architecture and developer documentation

- [Developer documentation index](docs/developer/README.md)
- [Architecture and implementation boundary](docs/developer/architecture/README.md)
- [Local development environment setup](docs/developer/development/local-environment-setup.md)
- [Frontend and Microsoft Entra setup](docs/developer/development/frontend-setup.md)
- [Human–AI collaboration and engineering workflow](docs/developer/collaboration/human-ai-engineering-workflow.md)

The developer documentation is part of this public repository and describes the design, implementation, local setup, and engineering workflow. Examples use synthetic development data. Never place credentials, tokens, private keys, production records, or confidential employer/customer material in the repository.

## Human–AI collaboration

This project is human-led and AI-assisted:

- The human project owner defines business requirements, prioritizes scope, evaluates trade-offs, and approves material design and implementation decisions.
- AI assists with design exploration, code drafting, test scenarios, debugging hypotheses, and documentation.
- Changes are reviewed against requirements, existing architecture, security boundaries, and test evidence before they are accepted.
- Database migrations, authorization behavior, and consequential workflow changes use explicit review and approval gates.
- Implementation status is documented separately from planned capabilities; AI-generated output is not treated as verified merely because it was generated.

See the [collaboration workflow](docs/developer/collaboration/human-ai-engineering-workflow.md) for the detailed process and responsibilities.

## Local development

Start with the [local environment setup guide](docs/developer/development/local-environment-setup.md). It covers the backend, independent PostgreSQL service, environment configuration, and API startup. The [frontend guide](docs/developer/development/frontend-setup.md) covers React setup and the Microsoft Entra identity flow.

## Automated testing

The backend test suite includes unit and PostgreSQL integration tests. In the latest local verification, **531 tests passed**: 522 in the regular suite and 9 PostgreSQL integration tests. The integration tests are opt-in and require a dedicated test database.

Run the regular suite and the PostgreSQL integration tests separately:

```bash
pytest -q
EF_RUN_POSTGRES_INTEGRATION=1 pytest -q backend/tests/integration/
```

The reported test count reflects this verification run and may change as coverage evolves.

## Engineering principles

- Evidence-grounded AI responses with explicit unknowns and source traceability.
- Tenant-aware and facility-aware authorization at application boundaries.
- No unrestricted LLM access to the database.
- Deterministic business rules for business-critical state transitions.
- Human approval for consequential quality decisions.
- Auditable workflows, automated tests, and explicit verification evidence.
- Clear separation between implemented capabilities and roadmap items.

## Project status

This is an actively developed portfolio project, not a claim of a fully deployed production service. Release 1 is in development; the AI assistant/RAG integration, complete end-to-end demonstration, deployment, and operational readiness work remain outstanding.

## Contact

I'm interested in connecting with engineering leaders, recruiters, and teams working on enterprise AI, Agentic AI, and software engineering.

- **LinkedIn:** [Connect with me](https://www.linkedin.com/in/sasiadusumilli/)
- **GitHub:** [View my GitHub profile](https://github.com/sasi223gmail)

Feel free to reach out for professional discussions, collaboration, or opportunities related to enterprise AI and application engineering.
