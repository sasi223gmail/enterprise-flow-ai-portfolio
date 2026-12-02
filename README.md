# EnterpriseFlow AI Portfolio

**Agentic AI applications for manufacturing quality and enterprise business operations.**

EnterpriseFlow AI is a portfolio of practical, end-to-end AI applications designed around real enterprise workflows. It demonstrates how AI agents, retrieval-augmented generation (RAG), workflow automation, and enterprise application architecture can work together to solve business problems.

## Project roadmap

| Release | Application | Business team | Status |
|---|---|---|---|
| 1 | AI-Assisted Manufacturing Quality Disposition | Quality | In development |
| 2 | AI-Assisted Corrective Action Management | Quality / Manufacturing | Planned |
| 3 | Material and Batch Genealogy Investigation | Quality / Production | Planned |
| 4 | Customer Payment Reconciliation | Finance | Planned |
| 5 | Document Processing and Approval | Operations / Finance | Planned |

## Release 1 — Quality Disposition

The first application focuses on helping manufacturing quality teams investigate failed inspections, understand relevant quality evidence, and make controlled disposition decisions.

Planned capabilities include:

- Inspection and measurement evidence management.
- Nonconformance identification and quality holds.
- Retrieval of relevant quality SOPs and specifications.
- AI-assisted investigation with evidence-backed recommendations.
- Human approval and controlled disposition workflows.
- A conversational Quality Team Assistant.
- Secure deployment on Microsoft Azure.

AI supports investigation and decision-making. Deterministic business rules and authorized human approvals govern consequential actions such as releasing a quality hold.

[Explore Release 1](docs/releases/release-1-quality-disposition/README.md)

## Architecture and engineering

The portfolio is being developed around:

- Python and FastAPI
- PostgreSQL
- React and TypeScript
- Agentic AI and LLM orchestration
- Retrieval-Augmented Generation (RAG)
- Enterprise authentication and authorization
- Evaluation, observability, and AI security
- Microsoft Azure

[Architecture overview](docs/architecture/README.md)

## Local development

- [Local installation and startup guide](docs/development/local-environment-setup.md) — prerequisites, local environment configuration, independent PostgreSQL setup, DBeaver connections, and the backend startup workflow.
- [Frontend installation and Microsoft Entra identity setup](docs/development/frontend-setup.md) — Node/npm setup, frontend installation and startup, tests/build, OIDC issuer and subject claims, and identity-link provisioning.

## Engineering principles

Each release is intended to be a complete, demonstrable business use case rather than an isolated prototype.

The project emphasizes:

- Grounded AI responses with traceable evidence.
- Tenant-aware access control and secure tool execution.
- Human oversight for consequential business decisions.
- Reusable enterprise application foundations.
- Testing, evaluation, monitoring, and operational readiness.

## Demonstrations

Release demonstrations, architecture diagrams, evaluation results, and verified deployment information will be published as each release is completed.

**Current focus:** Release 1 is in development.
