# EnterpriseFlow AI

**An AI-assisted enterprise application portfolio for manufacturing quality and business operations.**

EnterpriseFlow AI demonstrates how enterprise software engineering, controlled workflows, and AI capabilities can be combined to address operational business problems. The repository contains the application source code and its supporting engineering documentation.

The project is developed as a human-led, AI-assisted engineering effort. Business requirements, architecture choices, scope, and acceptance decisions remain human-owned. AI is used as an engineering collaborator for exploration, implementation assistance, test development, debugging, and documentation; its output is reviewed and verified before adoption.

## Project at a glance

| Area | Current direction |
|---|---|
| Architecture | Modular monolith |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Data | PostgreSQL with pgvector for governed MQT document retrieval |
| Frontend | React, TypeScript, Vite |
| Identity | Microsoft Entra ID using backend-managed OIDC sessions |
| AI | Provider-neutral AI gateway with Gemini adapter; MQT RAG and Quality Assistant orchestration implemented on the active Stage 9 branch, with live acceptance gates outstanding |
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
| 6 | Internal Quality Document Generation and Governance | Quality | Proposed — parked Release 1/Stage 9 requirements consolidated here; requires further discussion |

## Release 6 — Internal Quality Document Generation and Governance (Proposed)

Release 6 is the consolidated destination for **all parked document-related requirements** deferred from Release 1 / Stage 9. It remains a requirements backlog only; it is not approved for implementation, schema changes, database mutations, or delivery commitments.

See [Release 6 requirements and deferred backlog](docs/developer/releases/release-6-internal-quality-document-generation-governance/README.md).

**Scope boundary:** Release 1 / Stage 9 retains the implemented customer-specification framework, governed MQT RAG foundation, standalone assistant, and read-only operational sample/batch evidence. Future source-document onboarding, customer specification content validation, COA lifecycle/retrieval, and internal quality-document generation/governance are consolidated under Release 6.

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
- Stage 9 MQT quality-document RAG foundation, embedding lifecycle, governed retrieval, sample-scoped Quality Assistant orchestration, grounded-answer validation, and citation provenance are present across the active stacked Stage 9–13 pull requests.

### Remaining Release 1 acceptance and product work

- Complete remaining live operator acceptance for the stacked Stage 9–13 changes, including authenticated browser acceptance. The Stage 9 customer-workspace CI smoke tests pass; the full authenticated browser suite is deferred while the local Entra/Ubuntu Chromium session issue remains unresolved.
- Demonstrate citations, abstention, customer/internal evidence separation, and explicit conflict reporting when the internal specification and frozen inspection-plan snapshot differ.
- Complete operational observability, deployment, and a verified end-to-end demonstration.

The standalone **MQT Quality Assistant** workspace and customer-specification framework are implemented on the Stage 9 branch. Customer master/fallback records exist only as synthetic test data; no customer-specific limits or source documents have been loaded. The batch-to-document association schema is present. All future customer-source onboarding, specification-content validation, and COA lifecycle/retrieval requirements are now tracked under Release 6.

AI is intended to assist investigation and recommend actions. Deterministic application rules and authorized human approval govern consequential actions; an AI model does not independently approve a disposition or release a quality hold.

[Release 1 implementation details](docs/developer/releases/release-1-quality-disposition/README.md)

## Architecture and developer documentation

- [Developer documentation index](docs/developer/README.md)
- [Architecture and implementation boundary](docs/developer/architecture/README.md)
- [Local development environment setup](docs/developer/development/local-environment-setup.md)
- [Frontend and Microsoft Entra setup](docs/developer/development/frontend-setup.md)
- [Human–AI collaboration and engineering workflow](docs/developer/collaboration/human-ai-engineering-workflow.md)
- [Stage 9 implementation and validation guide](docs/developer/releases/release-1-quality-disposition/stage-9-implementation-and-validation.md)
- [Customer specifications and standalone MQT Quality Assistant requirements](docs/developer/releases/release-1-quality-disposition/stage-9-customer-specs-and-assistant-workspace.md)

The developer documentation is part of this public repository and describes the design, implementation, local setup, and engineering workflow. Examples use synthetic development data. Named chocolate companies in the customer demo are synthetic reference identities only; they do not imply actual commercial relationships or represent real customer specifications. Never place credentials, tokens, private keys, production records, or confidential employer/customer material in the repository.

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

The Stage 9 branch has recorded these local verification snapshots during development: backend suite **712 passed, 26 skipped**; PostgreSQL integration tests **17 passed**; frontend tests **36 passed**; frontend lint and production build passed. These recorded executions should not be treated as a substitute for checking the exact current PR head.

GitHub Actions run [#143](https://github.com/sasi223gmail/enterprise-flow-ai-portfolio/actions/runs/47682805685) on the current Stage 9 PR head completed successfully: backend, frontend, and Playwright jobs all passed. The Playwright CI job validates discovery of the authenticated suite and runs the three customer-workspace smoke tests; it does **not** run the full authenticated browser suite or validate the operator's live Entra session. The local full authenticated suite is deferred because Ubuntu Playwright Chromium is not completing Entra authentication. When authentication setup failed, the application test cases did not run; they are not recorded as test failures.

The PostgreSQL integration tests are opt-in and require a dedicated test database. Run the regular suite and PostgreSQL integration tests separately:

```bash
uv run pytest -q
EF_RUN_POSTGRES_INTEGRATION=1 uv run pytest -q tests/integration/
```

## Engineering principles

- Evidence-grounded AI responses with explicit unknowns and source traceability.
- Tenant-aware and facility-aware authorization at application boundaries.
- No unrestricted LLM access to the database.
- Deterministic business rules for business-critical state transitions.
- Human approval for consequential quality decisions.
- Auditable workflows, automated tests, and explicit verification evidence.
- Clear separation between implemented capabilities and roadmap items.

## Project status

This is an actively developed portfolio project, not a claim of a fully deployed production service. Release 1 remains in development. Stage 9 customer-specification governance and the standalone MQT Quality Assistant workspace are implemented on an open draft pull request. Automated backend, PostgreSQL integration, frontend, and customer-workspace smoke validations have passed as recorded above. Full authenticated browser acceptance remains an outstanding Stage 9 operator-acceptance item. Parked document ingestion, customer-source specification validation, COA lifecycle/retrieval, and internal document-generation requirements are consolidated under proposed Release 6.

## Contact

I'm interested in connecting with engineering leaders, recruiters, and teams working on enterprise AI, Agentic AI, and software engineering.

- **LinkedIn:** [Connect with me](https://www.linkedin.com/in/sasiadusumilli/)
- **GitHub:** [View my GitHub profile](https://github.com/sasi223gmail)

Feel free to reach out for professional discussions, collaboration, or opportunities related to enterprise AI and application engineering.
