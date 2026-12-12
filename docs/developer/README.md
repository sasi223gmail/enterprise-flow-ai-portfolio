# Developer Documentation
### From FDE solution context to implementation detail

This documentation is organized around how an enterprise solution is discovered, designed, integrated, governed, evaluated, and delivered. The root [README](../../README.md) is the concise portfolio overview; this index is the technical map for developers, reviewers, and engineering leaders.

## 1. Understand the business solution

- [Release 1 — AI-Assisted Manufacturing Quality Disposition](releases/release-1-quality-disposition/README.md) — business problem, users, workflow, implemented capabilities, controls, and delivery status.
- [Quality Team Agent — Requirements, Gaps, and Future Development](releases/release-1-quality-disposition/quality-team-agent-requirements-and-roadmap.md) — requirements, validation evidence, open gaps, priorities, and next increments.
- [Business Value Measurement — Demonstration Framework](releases/release-1-quality-disposition/business-value-measurement.md) — technical evaluation, operational impact, illustrative capacity scenarios, reporting rules, and future customer-pilot evidence.

## 2. Understand the enterprise architecture

- [Architecture overview](architecture/README.md) — FDE solution lifecycle, application boundaries, implemented backend capabilities, identity, authorization, data, AI, and governance.
- [Unified Quality Team Agent orchestration architecture](releases/release-1-quality-disposition/quality-team-agent-orchestration-architecture.md) — single-agent orchestration, evidence-provider boundaries, request lifecycle, security controls, and implementation alignment.
- [Governed MQT Quality-Document Retrieval — Requirements and Design](releases/release-1-quality-disposition/stage-9-rag-quality-requirements.md) — approved RAG scope, technology, document/chunk lifecycle, retrieval governance, authorization, and safety requirements.
- [Governed MQT Quality-Document Retrieval — Implementation and Validation](releases/release-1-quality-disposition/stage-9-implementation-and-validation.md) — implementation details, source/test inventory, validation commands, and engineering gates.
- [Customer specifications and assistant workspace](releases/release-1-quality-disposition/stage-9-customer-specs-and-assistant-workspace.md) — synthetic customer context, specification governance, conflict handling, and assistant workspace requirements.
- [Completion and readiness gates](releases/release-1-quality-disposition/stage-9-completion-and-production-readiness.md) — implementation boundaries, validation evidence, database non-mutation, and release gates.

## 3. Understand how the solution is engineered

- [Human–AI engineering workflow](collaboration/human-ai-engineering-workflow.md) — human ownership, AI collaboration, requirements-to-verification lifecycle, approval gates, and learning discipline.
- [MQT Sample Investigation design](engineering/mqt-sample-investigation-design.md) — Sample Number identity, investigation evidence contract, authorization boundaries, and implementation decisions.
- [Release 6 — Internal Quality Document Generation and Governance](releases/release-6-internal-quality-document-generation-governance/README.md) — proposed/deferred requirements only; not approved for implementation.

## 4. Set up and contribute

- [Third-party developer quick start](development/third-party-developer-quickstart.md) — prerequisites, cloning main, configuration, startup, tests, and contribution workflow.
- [Local environment setup](development/local-environment-setup.md) — Docker, PostgreSQL, Python, environment configuration, and backend startup.
- [Frontend setup](development/frontend-setup.md) — React/TypeScript development and Microsoft Entra sign-in.
- [Contribution guidelines](../../CONTRIBUTING.md) — branch, review, testing, and security expectations.

## 5. Evaluate the Quality Team Agent

- [50-case deterministic frontend evaluation](../../frontend/e2e/QUALITY_EVALUATION.md) — 40 Unified Quality Team Agent cases and 10 Sample Investigation cases; mocked UI/API regression only.
- [Live Entra/Gemini browser evaluation](../../frontend/e2e/QUALITY_LIVE_EVALUATION.md) — real authenticated API/provider/retrieval path, source-ID provenance, and latency measurement.
- [Browser evaluation and acceptance guide](../../frontend/e2e/README.md) — guarded test-environment setup and commands.

## Documentation and evidence integrity

These documents intentionally separate:
- **Implemented behavior** — present in source code and supported by tests or recorded verification.
- **Target architecture** — a design direction that may require further implementation or acceptance.
- **Open validation** — behavior not yet proven in the required runtime or customer context.
- **Illustrative assumptions** — scenario inputs, not observed operational outcomes.
- **Customer-validated outcomes** — unavailable until measured with an actual customer under an agreed pilot.

Northstar is fictional and all portfolio business records are synthetic. Historical test counts and validation statements are tied to their recorded commits and environments; rerun checks against the exact commit being evaluated. Do not infer production readiness, customer adoption, ROI, or realized savings from unit tests, mocked browser tests, or synthetic records.
