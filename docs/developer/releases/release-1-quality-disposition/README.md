# Release 1 — AI-Assisted Manufacturing Quality Disposition

## FDE case study: from quality operations to a governed AI workflow

This release is the flagship business scenario in the EnterpriseFlow AI portfolio. It demonstrates how an FDE-oriented engineer can connect operational discovery, requirements, enterprise integration, governed AI, human workflows, evaluation, and business-value measurement in one coherent solution.

### The operational problem

Manufacturing quality personnel may need to correlate inspection measurements, production-batch context, customer/product requirements, approved quality procedures, nonconformance history, and quality holds before deciding what action should be taken. Evidence is distributed across business records and controlled documents; missing or conflicting evidence must be visible rather than guessed.

### The solution delivered

EnterpriseFlow AI combines deterministic quality application services with one Unified Quality Team Agent. The assistant coordinates authorized, read-only evidence capabilities and governed document retrieval to support investigation. Formal disposition decisions remain in the existing controlled workflow and require authorized human action.

### FDE delivery capabilities demonstrated

| FDE responsibility | Evidence in this release |
|---|---|
| Business discovery and requirements | Quality investigation context, sample/batch workflows, specification applicability, evidence requirements, and explicit acceptance boundaries |
| Enterprise solution design | Modular-monolith architecture, API contracts, domain services, data ownership, and AI orchestration boundaries |
| Systems integration | React, FastAPI, PostgreSQL, Microsoft Entra, governed MQT documents, pgvector, and Gemini |
| Responsible agentic AI | One server-controlled agent orchestration flow, bounded evidence providers, source provenance, abstention, and no direct database access |
| Workflow governance | Deterministic quality rules, tenant/facility authorization, audit records, assigned human approvals, and controlled hold release |
| Evaluation and improvement | Automated tests, 50-case deterministic frontend suite, separate live Entra/Gemini evaluation, and open validation tracking |
| Business-value discipline | Technical metrics, operational impact aggregation, assumption-based scenarios, and a defined future customer-pilot measurement boundary |

### Business Value Measurement is a major product capability

The release includes an implemented measurement layer rather than treating value as a slide-deck estimate. It has separate technical evaluation and operational business-impact aggregators, report CLIs, unit tests, a deterministic 50-case frontend evaluation, and a separate live Entra/Gemini evaluation path.

The framework is deliberately careful about evidence:
- Mocked browser tests measure frontend regression behavior, not live AI quality.
- Live retrieval metrics are calculated only when retrieval was observed and expected source identifiers are curated.
- Operational time and cost metrics require explicit per-investigation observations.
- Assumption-based capacity calculations are labeled illustrative.
- No real-customer adoption, savings, or ROI is claimed.

See [Business Value Measurement — Demonstration Framework](business-value-measurement.md) for definitions, reporting contracts, CLI commands, and pilot requirements.

### Scope and maturity

Northstar Chocolate Manufacturing Group and its records are synthetic. This release is a portfolio implementation and local demonstration, not a production customer deployment. The unified assistant is a single-agent, server-controlled orchestration pattern; broader autonomous planning and multi-agent coordination are future directions. Implementation completion, live acceptance, customer validation, and production readiness are distinct gates.

---

**Business team:** Quality  
**Status:** In development

**Primary roadmap:** [Quality Team Agent — Requirements, Gaps, and Future Development](quality-team-agent-requirements-and-roadmap.md) — current validation results, requirements, known gaps, priorities, and planned follow-up.  
**Orchestration architecture:** [Unified Quality Team Agent Orchestration Architecture](quality-team-agent-orchestration-architecture.md) — single-agent architecture, evidence-provider boundaries, request lifecycle, security controls, and implementation increments.  
**Business value measurement:** [Business Value Measurement — Demonstration Framework](business-value-measurement.md) — separates measured technical results, illustrative synthetic scenarios, and future customer-validated outcomes.

## Business problem

Manufacturing quality teams investigate failed inspections, review batch evidence, consult specifications and standard operating procedures, and make controlled disposition decisions.

This application aims to reduce investigation effort while maintaining traceability, business controls, and human accountability.

## Proposed solution

An AI-assisted quality disposition application combining:

- Inspection and measurement records.
- Nonconformance and quality-hold management.
- Retrieval of relevant SOPs and product specifications.
- Evidence-grounded AI investigation.
- Human-reviewed disposition recommendations.
- Approval-controlled quality-hold release.

## Quality Team Agent

The conversational agent is intended to answer questions such as:

- What measurements were recorded for this batch?
- Which mandatory tests passed or failed?
- What inspection and nonconformance records are associated with this batch?
- Which SOP or specification passages are relevant?
- What evidence supports the proposed disposition?

Responses should distinguish recorded facts, source evidence, interpretation, and unknown information.

## Business controls

AI may investigate and recommend. It must not independently approve a disposition or release a quality hold.

The application will use authorized business services, role-based access, auditability, and human approval.

## Technology direction

- Python and FastAPI
- PostgreSQL
- React and TypeScript
- LLM orchestration and RAG
- Microsoft Azure

## Implemented foundation — Stage 4.20.1

The Portfolio backend includes a Quality Inspection application service with operations to start an inspection, record inspection measurements, and retrieve inspection details. The service applies deterministic quality rules and uses the caller-owned SQLAlchemy transaction; it does not commit independently.

Implemented controls include:

- Sampling is permitted only for a production batch in `PRODUCTION_RELEASED` status and an inspection plan in `ACTIVE` status.
- The batch is locked before sampling operations, and active quality holds block further sampling.
- Internal inspection requirements and customer requirements are validated as separate snapshot sources.
- Customer requirements supplement internal requirements and may tighten overlapping acceptance criteria; they cannot replace or loosen mandatory internal controls.
- Numeric-range, allowed-text-value, and tester-recorded PASS/FAIL criteria are evaluated deterministically by the service.
- A failed measurement ends the inspection for that sample and creates its nonconformance and quality hold within the caller-owned transaction.
- The service uses immutable/deep-copied snapshots for inspection and failure evidence.

## Implemented API foundation — Stage 4.20.2

FastAPI routes expose the Quality Inspection service under `/api/v1/quality`:

- `POST /production-batches/{batch_id}/inspections` — starts an inspection.
- `POST /inspections/{inspection_id}/measurements` — records a measurement.
- `GET /inspections/{inspection_id}` — retrieves inspection details and measurements.

The API derives organization, membership, and actor context from the authenticated principal. Clients cannot supply tenant or facility scope, or a calculated measurement result. Request schemas reject unexpected fields and enforce timezone-aware timestamps and measurement value constraints.

Authorization is tenant-scoped and facility-aware. The API resolves a production batch from the database before checking its facility scope; organization-wide role assignments and matching facility-scoped assignments are supported. Active role assignments, roles, role-permission mappings, and permissions are required. Inspection write operations lock the batch before the inspection; reads do not acquire those row locks.

Successful write routes commit the caller-owned transaction. Service errors are translated to HTTP 404 or 409 responses, while authorization and request validation use the corresponding HTTP status responses. Failed measurement processing remains within the application service's atomic nonconformance and quality-hold transaction.

### API health and readiness

The FastAPI application exposes two operational endpoints:

- `GET /health` — reports API process liveness and returns the service name and version. It does not depend on PostgreSQL.
- `GET /health/ready` — obtains a session through the runtime application database role and executes `SELECT 1`. It returns HTTP 200 when PostgreSQL is reachable and HTTP 503 with a generic error when the database query fails.

The readiness endpoint confirms basic database connectivity and query execution; it is not a substitute for migration-state validation or checks of every downstream dependency.

## Implemented quality disposition proposal service — commit `bf14a8f`

A deterministic application service creates a quality disposition proposal and hands it to the configured human approval workflow. Authenticated HTTP routes for disposition proposals and assigned human decisions are implemented; see the API section below.

The proposal service enforces the following controls:

- The organization must be active, and the nonconformance must belong to that organization and be in `OPEN` or `UNDER_REVIEW` status.
- An active quality hold is required.
- Only one disposition may be in `PENDING_APPROVAL` for a nonconformance at a time. Rejected proposals remain as history; after rejection and reassessment, a new proposal may be submitted.
- The service resolves the batch facility from the tenant-scoped production-batch reference and evaluates authorization against that facility.
- The proposer must have an active organization membership and `quality.dispositions.propose` permission. A human proposer must have an active user account; a non-human proposer must be the active `AUTOUSER` service principal.
- The active `QUALITY_DISPOSITION` approval policy must have a published version. Its `reviewer_membership_id` identifies the reviewer.
- The reviewer must be a different, active human organization member with an active user account and `quality.dispositions.approve` permission for the batch facility. AutoUser cannot act as reviewer.
- Supported proposal codes are `RELEASE`, `REWORK`, `SCRAP`, `RETURN_TO_SUPPLIER`, and `HOLD`.

For an accepted proposal, the service creates a `BusinessObjectReference`, a pending `ApprovalRequest`, a pending `ApprovalAssignment`, and a `QualityDisposition` in `PENDING_APPROVAL` status. It snapshots the nonconformance, failure evidence, source evidence, active quality hold, proposed disposition, rationale, and published policy/reviewer identity. The nonconformance moves to `DISPOSITION_PENDING`.

The service flushes its records but never commits or rolls back; transaction ownership remains with the caller. Human decision processing is implemented in `decide_quality_disposition(...)` in `backend/src/enterprise_flow_ai_api/services/mqt/quality_disposition_service.py` (commit `d0eeaf3`). Only the assigned active human reviewer may decide, and authorization is rechecked at decision time. Proposer self-approval is blocked; AutoUser cannot decide. Approval completes the approval request and assignment and records an `ApprovalDecision`. An approved `RELEASE` disposition releases the active quality hold with actor, timestamp, reason, and disposition reference recorded. Rejection returns the nonconformance to `UNDER_REVIEW` and leaves the hold active. Decision and hold-release audit events are recorded. The service leaves commit/rollback to the caller.


## Implemented quality disposition APIs — commit `d34218e`

The authenticated FastAPI routes now expose the proposal and human decision workflows under `/api/v1/quality`:

- `POST /nonconformances/{nonconformance_id}/dispositions` — creates a proposal and returns HTTP 201 with disposition, approval request, assignment, reviewer membership, and `PENDING_APPROVAL` status.
- `POST /dispositions/{disposition_id}/decision` — records an assigned reviewer's `APPROVED` or `REJECTED` decision and returns the disposition, approval, nonconformance, and quality-hold outcome.

The proposal route resolves the nonconformance within the authenticated organization, resolves its production-batch facility, and checks `quality.dispositions.propose` at that facility. The decision route passes organization and reviewer membership from the authenticated principal to the decision service; the client cannot nominate a reviewer. The decision service performs the authoritative assignment and reviewer authorization checks at decision time.

Both request schemas reject extra fields, including client-supplied proposer or reviewer identity. Rationale is required and nonblank; optional decision comments must be nonblank when supplied. Successful writes commit at the API boundary. Service errors, authorization failures, HTTP errors, and unexpected failures roll back. Service errors map to HTTP 404 (not found), 403 (authorization), or 409 (conflict).

The API tests cover successful proposal and decision responses, principal-derived actor context, authorization and conflict/not-found error mapping, rollback behavior, and rejection of client-supplied identities.

## Implemented Sample Number investigation API — commit `5430e7a`

The Quality API now exposes `GET /samples/{sample_number}/investigation` under `/api/v1/quality`. The route accepts the human-readable Sample Number, resolves it within the authenticated organization, derives the associated batch and facility, and requires `quality.inspections.read` at that facility. It calls the read-only investigation service and returns sample details, frozen inspection/customer requirement snapshots, batch/product/facility/plan context, ordered measurements, nonconformance and quality hold details, disposition history, approval requests/assignments, and explicit evidence gaps.

Unknown and cross-organization Sample Numbers return the same not-found behavior. Tenant and actor identity are derived from the authenticated principal, not supplied by the client. Successful reads do not commit; authorization and service failures roll back. The AI agent is not yet connected to this endpoint and must use this authorized application boundary rather than direct database access.

COA evidence remains explicitly unavailable because no verified COA model/source is currently present. No database migration was required.

## Database migration and environment isolation — commit `0015e1b`

The resubmission rule is enforced in PostgreSQL by migration `9b7d4e2c1a60`:

- The previous unconditional unique constraint on organization and nonconformance was replaced by a partial unique index covering only rows whose status is `PENDING_APPROVAL`.
- Historical rejected dispositions can remain associated with the nonconformance while a later proposal is created.
- The composite uniqueness constraint required by the quality-hold foreign key is retained.
- The migration downgrade checks for duplicate historical rows before restoring the original unconditional constraint; it stops rather than silently losing compatibility when duplicates exist.

Database targeting is explicit in Alembic. Use `-x database=application` for the application database and `-x database=test` for the dedicated integration-test database. Both targets are resolved from centralized settings; the integration fixture also reads the test database name from settings rather than maintaining a separate hardcoded name. Alembic uses the migration role, while the API uses the restricted runtime role.

Both local databases were verified at Alembic revision `9b7d4e2c1a60`. The PostgreSQL integration tests verify the database-backed AutoUser provisioning behavior, the partial index, and pending-disposition uniqueness.

## Historical verification snapshots

The test results below are historical snapshots tied to the listed commits. They are not a claim about the current branch head; rerun the checks against the exact commit being evaluated before reporting current results.

## Verification status at the recorded commits

Latest backend verification after commit `d34218e`:

- Full suite with `EF_RUN_POSTGRES_INTEGRATION=1`: **497 passed**.
- The enabled PostgreSQL integration suite includes four AutoUser provisioning tests, two quality-disposition partial-index/uniqueness tests, and two human approval/rejection lifecycle tests.
- The decision integration tests execute the proposal and decision services against persisted PostgreSQL organization, membership, role/permission, approval-policy, batch, inspection, nonconformance, and quality-hold records.
- Both decision outcomes are covered: approval releases the hold for the proposed `RELEASE` disposition; rejection retains the hold and returns the nonconformance to `UNDER_REVIEW`.
- The tests verify approval decision, assignment, request, disposition, nonconformance, hold, and audit-event persistence. The integration fixture uses the dedicated test database and rollback-only caller-owned transactions.
- Ruff lint checks passed.
- Ruff formatting check passed; all 139 Python files were already formatted.
- Alembic reports a single head: `9b7d4e2c1a60`.
- Earlier checks confirmed both the application and test migration targets at revision `9b7d4e2c1a60`, and verified the test database's partial unique index directly.
- Earlier live local checks verified `/health` and `/health/ready` against the running Portfolio PostgreSQL service.

## Historical backend verification — commit `5430e7a`

- Full suite with `EF_RUN_POSTGRES_INTEGRATION=1`: **510 passed**.
- Ruff lint: passed.
- Ruff format check: all 140 Python files already formatted.
- Alembic: single head `9b7d4e2c1a60`.
- No schema migration was required for Sample investigation retrieval.

## Implemented Sample Investigation frontend and session integration — Stage 7.3.2

Commit `4234e30` integrates the authenticated session into the React Sample Investigation experience.

- The frontend calls `GET /api/v1/auth/session` on initial load using the backend-managed session cookie.
- The backend validates the session through the authenticated-principal dependency and returns safe user display information and organization details. Unauthenticated requests return HTTP 401.
- The header displays a session-checking state, then the signed-in user's display name, email, and organization, or a Microsoft sign-in link when unauthenticated.
- Session verification failures are displayed without exposing tokens, session identifiers, or OIDC claims.
- The Sample Investigation screen remains read-only. Quality evidence is retrieved through the authorized Sample Number investigation endpoint; the frontend does not implement business authorization or mutate quality state.
- Entra OIDC and the HttpOnly `ef_session` cookie remain the only authentication/session mechanism. No MSAL client flow or browser token storage was added.
- No database migration was required.

Verification after commit `4234e30`:
- Frontend: **20 tests passed**, with no React `act(...)` warnings.
- Frontend ESLint: passed.
- Frontend TypeScript and Vite production build: passed.
- Backend: **504 passed, 9 skipped**.
- Backend Ruff: passed.

## Governed MQT Quality-Document Retrieval — delivery status and Release 6 handoff

**Implementation status: Complete for the agreed engineering scope; functional retrieval validation remains open.** The delivered scope includes the standalone Quality Team Agent, customer-specification governance framework and resolver, governed MQT RAG controls, and read-only sample/batch operational evidence. The typed batch-to-document association schema is a foundation only; Governed MQT Quality-Document Retrieval does not claim a complete COA document lifecycle or positive COA retrieval.

All deferred document-lifecycle requirements—including internal document source registration, source-system/document generation integration, complete version and revision lifecycle, extraction and processing, versioned chunk/embedding lifecycle integration, human approval and revocation, approved-content retrieval lifecycle, audit history/governance workspace, customer source-document onboarding/content validation, and COA registration/ingestion/approval/retrieval—are consolidated under [Release 6](../release-6-internal-quality-document-generation-governance/README.md). Release 6 remains proposed and requires further discussion and explicit implementation approval.

The recorded backend, PostgreSQL integration, frontend, and customer-workspace smoke validations passed. Full authenticated browser acceptance is explicitly deferred by project-owner decision until the local Entra/Ubuntu Chromium session issue resolves. This is a non-blocking validation deferral. Separately, Quality Team Agent Q&A testing has identified open retrieval-validation work for quality test-method and manufacturing/injection documents; see the [Quality Team Agent requirements and outstanding-work checklist](quality-team-agent-requirements-and-roadmap.md).

## Quality Team Agent Q&A validation status

Nine conversational tests have been completed. Tests 5–7 demonstrated product-specification retrieval and evidence-boundary handling, with the qualification that the Miami tests do not independently prove facility isolation. Tests 1–3 were partial, Test 4 was an expected abstention because the COA had no recorded governance approval decision, and Tests 8–9 did not demonstrate retrieval of the quality test-method or manufacturing/injection documents.

A read-only governance check confirmed the COA was active, available, extracted, chunked, and embedded, but had no governance decision and no active batch links. COA lifecycle and batch association remain Release 6 scope. The current eligibility of `NS-CHIPS-METHOD-001` and `NS-CHIPS-INJECTION-001` has not yet been verified; their non-retrieval is not yet a confirmed defect.

The active P0/P1/P2 actions, test-by-test evidence, and change-control boundaries are maintained in the [Quality Team Agent requirements and outstanding-work checklist](quality-team-agent-requirements-and-roadmap.md). Do not change governance state or database content to make a test pass.

## Remaining Release 1 delivery work

- Complete broader live operator acceptance and evidence review.
- Complete deployment, operational observability, and end-to-end demonstration.

These are Release 1 product validation and delivery activities. They do not reopen the completed Governed MQT Quality-Document Retrieval implementation scope and are separate from the proposed Release 6 document-lifecycle workstream.

## Demonstration

The end-to-end scenario, screenshots, architecture details, evaluation results, and deployment information will be added after implementation and verification.


## Quality Team Agent implementation and technical references

- [Governed MQT Quality-Document Retrieval — MQT quality-document RAG foundation](governed-mqt-quality-document-retrieval-rag-quality-requirements.md)
- [Quality Team Agent — Tool Workflow, Routes, and Validation](stage-10-quality-assistant-tools.md)

- [Quality Team Agent — Requirements, Gaps, and Future Development](quality-team-agent-requirements-and-roadmap.md) — current Q&A test findings, proposed business/technical requirements, evaluation framework, and future roadmap.
