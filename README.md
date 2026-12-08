# EnterpriseFlow AI

**An enterprise application engineering portfolio demonstrating AI-assisted manufacturing quality workflows.**

EnterpriseFlow AI is an end-to-end portfolio application that brings together a React experience, a Python/FastAPI service layer, PostgreSQL, enterprise identity, controlled business workflows, and a governed AI assistant. Its first delivery focuses on manufacturing quality investigation and human-controlled disposition.

The project demonstrates how an engineer can translate operational requirements into an integrated enterprise solution: discover business context, enforce tenant and facility boundaries, connect systems, retrieve governed evidence, and keep consequential decisions with authorized people.

## Start here

| I want to... | Start with |
|---|---|
| Understand the project and delivery roadmap | This README and the [Release 1 — Quality Team Agent roadmap](docs/developer/releases/release-1-quality-disposition/quality-team-agent-requirements-and-roadmap.md) |
| Review the business solution | [Release 1 — AI-Assisted Manufacturing Quality Disposition](docs/developer/releases/release-1-quality-disposition/README.md) |
| Understand the system architecture | [Architecture overview](docs/developer/architecture/README.md) |
| Understand the unified Quality Team Agent | [Unified orchestration architecture](docs/developer/releases/release-1-quality-disposition/quality-team-agent-orchestration-architecture.md) |
| Understand how business value is measured in the demo | [Business Value Measurement framework](docs/developer/releases/release-1-quality-disposition/business-value-measurement.md) |
| Explore the frontend implementation | [Frontend README](frontend/README.md) |
| Explore the backend implementation | [Backend README](backend/README.md) |
| Clone and run it locally | [Third-Party Developer Quick Start](docs/developer/development/third-party-developer-quickstart.md) |
| Configure backend, database, and local environment | [Local Development Environment Setup](docs/developer/development/local-environment-setup.md) |
| Run the React frontend and understand sign-in | [Frontend and Microsoft Entra Setup](docs/developer/development/frontend-setup.md) |
| Understand implementation details | [Developer documentation index](docs/developer/README.md) |
| Contribute code | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Project at a glance

| Area | Technology / direction |
|---|---|
| Architecture | Modular monolith |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Data | PostgreSQL 18; pgvector for governed MQT document retrieval |
| Frontend | React, TypeScript, Vite |
| Identity | Microsoft Entra ID using backend-managed OIDC sessions |
| AI | Provider-neutral gateway with Gemini adapter; Gemini generation and embeddings |
| RAG | Approved-evidence retrieval, citation provenance, and governed document lifecycle |
| Local environment | Docker Compose |
| Cloud direction | Microsoft Azure |

## Product overview

**Release 1 — AI-Assisted Manufacturing Quality Disposition** is the first end-to-end business solution in the portfolio. It combines deterministic quality processing with an evidence-grounded **Quality Team Agent**. The agent helps quality personnel investigate samples and batches, understand applicable specifications, and identify missing evidence. It does not make formal disposition decisions or release quality holds.

### Core capabilities


- Deterministic quality inspection and measurement processing.
- Nonconformance and quality-hold workflows.
- Authenticated, tenant-aware and facility-aware quality APIs.
- Disposition proposal and assigned human approval/rejection workflows.
- Approval-controlled release of a quality hold for an approved RELEASE disposition.
- Sample and production-batch investigation evidence.
- Customer-specific product specification resolution with controlled fallback and customer isolation.
- PostgreSQL/pgvector quality-document RAG foundation and governed retrieval.
- A standalone Quality Team Agent workspace with evidence-grounded responses, citation validation, and insufficient-evidence abstention.
- React frontend, FastAPI backend, automated tests, and CI workflows.

The Quality Team Agent supports investigation; it does not independently approve dispositions, release quality holds, or bypass authorized human decisions.

### Application layers

```mermaid
flowchart TB
    U[Quality team user] --> FE[React + TypeScript frontend]
    FE --> API[FastAPI REST API]
    API --> AUTH[Entra OIDC + tenant and facility authorization]
    API --> SVC[Quality application services]
    SVC --> DB[(PostgreSQL 18 + pgvector)]
    SVC --> AI[Provider-neutral AI gateway]
    AI --> GEM[Gemini generation and embeddings]
    DB --> GOV[Governed quality documents and audit records]
    GOV --> SVC
```

The frontend, backend, data layer, and AI integration are documented separately for developers; the [architecture overview](docs/developer/architecture/README.md) explains their boundaries and security responsibilities.

## Agentic AI direction

EnterpriseFlow AI is being developed toward an agentic enterprise platform in which AI agents can understand business context, retrieve authorized evidence, coordinate application capabilities, and support multi-step workflows under explicit permissions and governance.

The implemented Quality Team Agent and RAG orchestration provide a foundation for this direction. Broader autonomous and multi-agent workflows remain an evolving roadmap, not a claim that every planned agent capability is already delivered.

## Release roadmap

| Release | Application | Business team | Status |
|---|---|---|---|
| 1 | [Manufacturing Quality Disposition and Quality Team Agent](docs/developer/releases/release-1-quality-disposition/README.md) · [Quality Team Agent requirements and roadmap](docs/developer/releases/release-1-quality-disposition/quality-team-agent-requirements-and-roadmap.md) | Quality | In development |
| 2 | Corrective Action Management | Quality / Manufacturing | Planned |
| 3 | Material and Batch Genealogy Investigation | Quality / Production | Planned |
| 4 | Customer Payment Reconciliation | Finance | Planned |
| 5 | Document Processing and Approval | Operations / Finance | Planned |
| 6 | Internal Quality Document Generation and Governance | Quality | Proposed; requirements backlog only |

Release 6 consolidates deferred document-related requirements. It is not approved for implementation, schema changes, database mutations, or delivery commitments. See the [Release 6 requirements and deferred backlog](docs/developer/releases/release-6-internal-quality-document-generation-governance/README.md).

## Architecture and engineering principles

- Evidence-grounded AI responses with explicit unknowns and source traceability.
- Tenant-aware and facility-aware authorization at application boundaries.
- No unrestricted LLM access to the database.
- Deterministic business rules for business-critical state transitions.
- Human approval for consequential quality decisions.
- Auditable workflows, automated tests, and explicit verification evidence.
- Clear separation between implemented capabilities and roadmap items.

See the [architecture overview](docs/developer/architecture/README.md) and [human–AI engineering workflow](docs/developer/collaboration/human-ai-engineering-workflow.md).

## Developer onboarding

The repository is public and includes an MIT License. Developers can clone the `main` branch, explore the source, run a local development environment, fork the project, and submit pull requests.

**Quick start:**

```bash
git clone https://github.com/sasi223gmail/enterprise-flow-ai-portfolio.git
cd enterprise-flow-ai-portfolio
git switch main
```

Then follow the [Third-Party Developer Quick Start](docs/developer/development/third-party-developer-quickstart.md).

A local clone is an independent development environment. It does not provide access to the maintainer's Microsoft Entra tenant, user accounts, database, Gemini credentials, or any hosted deployment. Developers must configure their own local services and credentials to exercise protected and AI-backed features. There is currently no hosted public demo or managed developer environment.

## Security and data boundaries

Use synthetic development data only. Never commit credentials, tokens, private keys, production records, or confidential employer/customer material. Do not connect a local clone to a production or shared database. Preserve tenant/facility authorization, document governance, audit behavior, and human approval controls.

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution expectations and security guidance.

## Project status and verification

This is an actively developed portfolio project, not a claim of a fully deployed production service. The Governed MQT Quality-Document Retrieval implementation is present in `main`. Automated checks are available through GitHub Actions; consult the [Actions history](https://github.com/sasi223gmail/enterprise-flow-ai-portfolio/actions) for results associated with individual commits.

Historical test counts in engineering notes are snapshots from specific commits and are not guarantees for the current branch head. Re-run the relevant checks against the exact commit being evaluated. Full authenticated browser acceptance and production deployment/operational readiness are separate validation activities and should not be inferred from passing unit tests or CI alone.

## Human–AI collaboration

- The human project owner defines business requirements, prioritizes scope, evaluates trade-offs, and approves material design and implementation decisions.
- AI assists with design exploration, code drafting, test scenarios, debugging hypotheses, and documentation.
- Changes are reviewed against requirements, architecture, security boundaries, and test evidence before adoption.
- Database migrations, authorization behavior, and consequential workflow changes use explicit review and approval gates.

See the [collaboration workflow](docs/developer/collaboration/human-ai-engineering-workflow.md).

## Contact

I'm interested in connecting with engineering leaders, developers, and teams working on enterprise AI, Agentic AI, and software engineering.

- **LinkedIn:** [Connect with me](https://www.linkedin.com/in/sasiadusumilli/)
- **GitHub:** [View my GitHub profile](https://github.com/sasi223gmail)

Feel free to reach out for professional discussions, collaboration, or opportunities related to enterprise AI and application engineering.
