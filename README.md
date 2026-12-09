# EnterpriseFlow AI
### An FDE-oriented portfolio in enterprise application engineering and governed agentic AI

**From operational problem discovery to an integrated, evidence-grounded AI workflow—with business-value measurement built in.**

EnterpriseFlow AI is a hands-on enterprise application portfolio built around a realistic manufacturing quality scenario. It demonstrates how an experienced enterprise technology professional can translate operational needs into a governed AI-enabled solution: understand the workflow, clarify requirements, integrate business systems, enforce enterprise controls, deliver an AI assistant, evaluate its behavior, and define how outcomes should be measured.

The project uses a fictional demonstration organization, **Northstar Chocolate Manufacturing Group**, and synthetic records. It is a portfolio demonstration—not a customer deployment or a claim of realized customer ROI.

[Explore the architecture](docs/developer/architecture/README.md) · [Read the FDE solution story](docs/developer/releases/release-1-quality-disposition/README.md) · [Review Business Value Measurement](docs/developer/releases/release-1-quality-disposition/business-value-measurement.md) · [Developer guide](docs/developer/README.md)

---

## The portfolio story: how an FDE approaches an enterprise problem

A Forward Deployed Engineer works at the intersection of customer operations, product engineering, and delivery. The work is not simply implementing a requested feature. It is understanding the customer's environment, translating ambiguous needs into an actionable solution, integrating with enterprise systems, and proving that the solution behaves safely and creates measurable value.

EnterpriseFlow AI uses one end-to-end manufacturing quality scenario to demonstrate that delivery mindset.

| FDE delivery responsibility | How the project demonstrates it |
|---|---|
| Understand the business problem | Models sample failures, batch investigations, specifications, evidence gaps, quality holds, and disposition workflows |
| Discover and clarify requirements | Defines business context, user needs, acceptance rules, evidence expectations, and workflow boundaries |
| Translate business to technology | Maps quality operations into domain services, APIs, data contracts, identity, and UI workflows |
| Design an enterprise solution | Uses a modular-monolith architecture with explicit application, data, AI, and governance boundaries |
| Integrate into the environment | Connects React, FastAPI, PostgreSQL, Microsoft Entra ID, governed documents, and Gemini through controlled interfaces |
| Deliver a useful AI capability | Implements a unified Quality Team Agent that combines authorized operational evidence and approved document retrieval |
| Establish trust and controls | Enforces tenant/facility authorization, source provenance, evidence-gap disclosure, human approval, and auditability |
| Evaluate and improve | Separates deterministic regression, live AI/retrieval evaluation, technical metrics, and operational outcome measurement |
| Communicate business value | Provides a measurement framework that distinguishes observed engineering results, illustrative assumptions, and future customer-validated outcomes |

This is the central portfolio narrative: **problem discovery → solution design → enterprise integration → governed AI workflow → evaluation → business-value measurement.**

## Flagship capability: Business Value Measurement

Business Value Measurement is a first-class capability of this project—not an afterthought or a collection of dashboard numbers. It demonstrates how an FDE can define success before claiming impact, instrument the solution, and communicate evidence honestly.

The framework separates three evidence classes:

1. **Measured technical results** — repeatable evaluation and runtime measurements from the synthetic portfolio environment.
2. **Illustrative operational scenarios** — explicitly assumed manual/assisted workflow inputs used to demonstrate a future value calculation.
3. **Customer-validated outcomes** — baseline and outcome measurements collected with a real customer under an agreed pilot. These are not currently available.

### What is implemented

| Measurement layer | Capability | What it does—and does not prove |
|---|---|---|
| Technical AI evaluation | Offline evaluation-run aggregation | Calculates latency distributions, retrieval success, evidence coverage, citation validity, evaluation pass rate, and provider failure rate when the input contains the required observations |
| Frontend regression | 50 deterministic Playwright cases: 40 Unified Quality Team Agent + 10 Sample Investigation | Measures mocked frontend behavior and browser test duration; it is not a live Gemini or retrieval-quality benchmark |
| Live AI evaluation | Separate Entra-authenticated browser evaluation against the real backend, Gemini, and governed retrieval path | Captures API/browser latency, provider metadata, retrieved source IDs, and citation provenance where observed; results depend on curated test cases and available approved evidence |
| Operational impact | Offline aggregation of per-investigation records | Calculates time differences, evidence completeness, escalation/acceptance rates, and optional cost metrics when supplied |
| Illustrative capacity scenario | Separate assumption-based calculator | Shows potential capacity value from explicit inputs; it is not realized savings, cost reduction, or customer ROI |

The implementation is intentionally transparent about missing observations: unavailable retrieval or outcome data remain null rather than being reported as zero or a false failure. The framework does not persist analytics, silently query operational databases, or turn mocked browser tests into claims about live AI quality.

**Why this matters for FDE work:** it connects technical performance to the customer's operating workflow, defines the evidence required to assess outcomes, and creates a responsible path from a proof of concept to a measurable customer pilot.

Read the [Business Value Measurement framework](docs/developer/releases/release-1-quality-disposition/business-value-measurement.md) for metric definitions, input contracts, CLI usage, assumptions, test boundaries, and pilot requirements.

## Flagship solution: AI-assisted manufacturing quality

**Release 1 — AI-Assisted Manufacturing Quality Disposition** is the current end-to-end business scenario.

Quality teams need to investigate failed samples, understand batch context, compare measurements with applicable requirements, review approved procedures and specifications, identify missing evidence, and make controlled disposition decisions.

The application brings those capabilities together through deterministic quality services and a unified **Quality Team Agent**.

### Business capabilities

- Sample and production-batch investigation with traceable operational evidence.
- Deterministic inspection and measurement evaluation.
- Nonconformance and quality-hold workflows.
- Customer/product specification resolution with controlled precedence and source traceability.
- Governed MQT quality-document retrieval using PostgreSQL/pgvector and Gemini embeddings.
- Evidence-grounded assistant responses with citations and explicit insufficient-evidence behavior.
- Disposition proposal and assigned human approval/rejection workflows.
- Approval-controlled release of quality holds.
- Technical and operational business-value measurement.

### Agentic AI: bounded orchestration, not unrestricted autonomy

The current implementation is a **single Unified Quality Team Agent** within a server-controlled orchestration flow. It coordinates bounded application capabilities—sample investigation, batch context, customer/product specification resolution, and governed document retrieval—to produce one evidence-grounded response.

This is an agentic application pattern because the assistant is connected to contextual business capabilities and orchestrates evidence gathering as part of a workflow. It is **not** a multi-agent system, an unrestricted autonomous operator, or a model with direct database access. Broader autonomous planning and multi-agent coordination remain future directions, not delivered claims.

The assistant is read-only for consequential quality state. It cannot approve dispositions, change inspection results, approve/revoke documents, or release quality holds. Deterministic application services and authorized human approvers retain those responsibilities.

See the [Unified Quality Team Agent orchestration architecture](docs/developer/releases/release-1-quality-disposition/quality-team-agent-orchestration-architecture.md).

## Enterprise architecture and engineering

| Layer | Implementation |
|---|---|
| User experience | React, TypeScript, Vite |
| API and application services | Python 3.12, FastAPI, SQLAlchemy |
| Data platform | PostgreSQL 18; pgvector for governed MQT retrieval |
| Identity | Microsoft Entra ID with backend-managed OIDC sessions |
| AI integration | Provider-neutral AI gateway with Gemini adapter |
| Retrieval | Approved-evidence retrieval, version-aware document lifecycle, citation provenance |
| Workflow controls | Tenant/facility authorization, deterministic business rules, assigned human approval, audit records |
| Local development | Docker Compose, uv, npm, Playwright |
| Cloud direction | Microsoft Azure |

The backend is a modular monolith. Business rules and authorization remain in application services and API boundaries; the LLM receives bounded, authorized evidence and does not receive unrestricted database access.

## What this project demonstrates about enterprise FDE delivery

- **Customer and stakeholder orientation:** start with operational users, process constraints, and business outcomes.
- **Requirements discovery and business analysis:** turn ambiguous workflow needs into explicit requirements, contracts, and acceptance criteria.
- **Enterprise solution architecture:** make integration, identity, security, data ownership, and operational boundaries part of the design.
- **Cross-functional translation:** connect quality-domain language with application services, APIs, data models, and user experience.
- **Integration engineering:** coordinate frontend, backend, identity, database, document retrieval, and AI provider boundaries.
- **Responsible AI engineering:** ground answers in authorized evidence, validate provenance, expose uncertainty, and retain human decision authority.
- **Outcome measurement:** distinguish technical evaluation from workflow impact and customer-validated value.
- **Delivery discipline:** use incremental implementation, automated tests, explicit approval gates, documentation, and Git-based change control.

## Delivery roadmap

| Release | Business capability | Status |
|---|---|---|
| 1 | Manufacturing Quality Disposition and Quality Team Agent | Active portfolio delivery; implementation and broader acceptance are tracked separately |
| 2 | Corrective Action Management | Planned |
| 3 | Material and Batch Genealogy Investigation | Planned |
| 4 | Customer Payment Reconciliation | Planned |
| 5 | Document Processing and Approval | Planned |
| 6 | Internal Quality Document Generation and Governance | Proposed requirements backlog; not approved for implementation |

Release status and acceptance gaps are maintained in the [developer roadmap](docs/developer/README.md) and the [Release 1 requirements and roadmap](docs/developer/releases/release-1-quality-disposition/quality-team-agent-requirements-and-roadmap.md).

## Start here

| If you want to... | Read |
|---|---|
| Understand the FDE solution story and business workflow | [Release 1 — Quality solution](docs/developer/releases/release-1-quality-disposition/README.md) |
| See how business value is defined and measured | [Business Value Measurement](docs/developer/releases/release-1-quality-disposition/business-value-measurement.md) |
| Understand the agent and evidence orchestration | [Quality Team Agent architecture](docs/developer/releases/release-1-quality-disposition/quality-team-agent-orchestration-architecture.md) |
| Review system boundaries and security | [Architecture overview](docs/developer/architecture/README.md) |
| Explore requirements, gaps, and next increments | [Quality Team Agent roadmap](docs/developer/releases/release-1-quality-disposition/quality-team-agent-requirements-and-roadmap.md) |
| Understand the human-led AI engineering approach | [Human–AI engineering workflow](docs/developer/collaboration/human-ai-engineering-workflow.md) |
| Run the project locally | [Third-party developer quick start](docs/developer/development/third-party-developer-quickstart.md) |
| Run deterministic and live browser evaluations | [Browser evaluation guide](frontend/e2e/README.md) |
| Explore backend and frontend setup | [Backend README](backend/README.md) · [Frontend README](frontend/README.md) |

## Local developer quick start

The repository is public and includes an MIT License. Clone the default branch and follow the environment guide:

~~~bash
git clone https://github.com/sasi223gmail/enterprise-flow-ai-portfolio.git
cd enterprise-flow-ai-portfolio
git switch main
~~~

Then follow the [Third-Party Developer Quick Start](docs/developer/development/third-party-developer-quickstart.md).

A local clone does not provide access to the maintainer's Microsoft Entra tenant, user accounts, database, Gemini credentials, or a hosted deployment. Developers must configure their own local services and credentials. There is currently no hosted public demo or managed developer environment.

## Demo data, security, and evidence boundaries

- Northstar and all associated customers, employees, batches, samples, measurements, and documents are synthetic demonstration data.
- Do not commit credentials, tokens, private keys, production records, or confidential employer/customer material.
- Do not connect a local clone to a production or shared database.
- Preserve tenant/facility authorization, document governance, audit behavior, and human approval controls.
- Do not present illustrative capacity calculations as realized savings or customer ROI.
- Do not describe mocked UI tests as live AI/retrieval evaluations.
- Do not describe the portfolio as a production deployment or claim customer adoption.

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [measurement framework](docs/developer/releases/release-1-quality-disposition/business-value-measurement.md).

## Project status and verification

This is an actively developed portfolio project. Source code, automated tests, and evaluation tooling are available in the repository, but passing automated tests do not by themselves establish customer acceptance, production deployment, or operational readiness. Verification statements must be tied to the exact commit and environment evaluated; historical test counts are snapshots, not guarantees for the current branch.

## About the project

This portfolio is intended to demonstrate enterprise application engineering and an FDE-oriented approach to delivering governed AI solutions. It is built around real-world enterprise integration patterns and a synthetic manufacturing quality use case.

- **LinkedIn:** [Connect professionally](https://www.linkedin.com/in/sasiadusumilli/)
- **GitHub:** [View the project owner's GitHub profile](https://github.com/sasi223gmail)

Professional discussions and opportunities related to enterprise application engineering, enterprise AI, and Forward Deployed Engineering are welcome.
