# EnterpriseFlow AI — FDE Architecture and Engineering Overview

This document explains how the portfolio translates an operational manufacturing-quality problem into an integrated enterprise application. It is written for engineers and technical reviewers who want to understand the solution boundaries behind the [FDE portfolio story](../../../README.md).

## FDE solution lifecycle

| Delivery stage | Engineering question | EnterpriseFlow AI implementation |
|---|---|---|
| Discover | What problem is the business trying to solve? | Quality investigation, specification review, evidence gaps, holds, and disposition workflows |
| Define | What does a safe and useful outcome require? | Typed contracts, deterministic rules, explicit evidence requirements, and acceptance criteria |
| Design | Where should responsibilities live? | Modular-monolith API, domain services, identity boundary, data layer, AI orchestration, and governance |
| Integrate | How does the solution fit the enterprise environment? | React, FastAPI, PostgreSQL, Entra ID, governed documents, pgvector, and Gemini |
| Govern | What must the AI never bypass? | Tenant/facility authorization, approved-source retrieval, human approval, audit, and read-only agent boundaries |
| Evaluate | How do we know the system behaves as intended? | Unit/integration tests, deterministic browser evaluation, separate live evaluation, provenance validation |
| Measure | How could operational value be established? | Separate technical metrics, operational workflow observations, illustrative scenarios, and future customer-pilot outcomes |

The architecture is intentionally explicit about what is implemented, what remains an acceptance activity, and what is only a future direction. It does not claim a multi-agent system or unrestricted autonomous execution.

## Architecture direction

## Architecture direction

EnterpriseFlow AI is designed as a modular enterprise application with AI capabilities integrated into controlled business workflows.

The architecture separates business rules, application services, data access, AI orchestration, and user interaction. The current backend is a modular monolith: domain capabilities are organized into modules and exposed through a FastAPI application rather than independently deployed microservices.

## High-level components

1. **User experience:** React and TypeScript; the read-only MQT Sample Investigation experience is implemented, with additional business-team screens planned.
2. **Application API:** Python and FastAPI REST services under the versioned `/api/v1` prefix.
3. **Business domain:** Manufacturing quality, batch traceability, finance, and document workflows.
4. **Data platform:** PostgreSQL and controlled document storage.
5. **AI services:** LLM orchestration, RAG, retrieval, and authorized application tools.
6. **Governance:** Authentication, authorization, human approval, audit, evaluation, and observability.
7. **Cloud platform:** Microsoft Azure.

## Implemented backend foundation

The implementation below is the technical foundation for the FDE delivery story: business rules and access control are enforced by the application, while the AI layer consumes bounded evidence and returns a validated explanation.

### Verification evidence note

Test counts and verification statements in this architecture record are historical snapshots associated with the commits named in the text. They are not a claim that the current branch head has been tested. Re-run the backend, frontend, lint, formatting, migration, and integration checks against the exact commit under review before describing them as current.

The Release 1 Quality Inspection capability establishes the current API and application-service pattern:

- Quality HTTP routes are grouped under `/api/v1/quality`.
- Service liveness is exposed at `GET /health`; it reports API service status, name, and version without requiring PostgreSQL.
- Database readiness is exposed at `GET /health/ready`; it uses the runtime application-role session to execute `SELECT 1`, returning HTTP 200 when available and HTTP 503 when the database query fails.
- Request and response contracts are defined with typed Pydantic schemas.
- Authenticated organization and membership context is resolved by the shared principal dependency; tenant identity and actor membership are not accepted from request bodies.
- Quality authorization resolves the production batch and its facility from tenant-scoped database records before evaluating role permissions.
- Organization-wide and facility-scoped role assignments are supported, with active role, assignment, permission mapping, and permission checks.
- Inspection writes acquire locks in batch-then-inspection order; the inspection detail route does not acquire those write locks.
- The application service owns deterministic inspection and measurement rules but leaves transaction commit/rollback to its caller. API write routes commit successful operations and roll back failures.
- Failed measurements create their nonconformance and quality hold within the application service's transaction boundary.

### Quality disposition proposal and approval handoff

The MQT quality disposition application service adds a deterministic service-layer proposal path:

- It requires an active organization, an organization-scoped eligible nonconformance, an active quality hold, and a resolvable production-batch facility.
- Proposer authorization is checked against the batch facility. Both authorized active human memberships and the active `AUTOUSER` service principal may propose when granted `quality.dispositions.propose`.
- The service requires an active `QUALITY_DISPOSITION` policy with a published version. The configured reviewer must be a different active human membership with an active user account and facility-effective `quality.dispositions.approve` permission.
- A proposal creates a business-object reference, pending approval request, pending human assignment, and `PENDING_APPROVAL` quality disposition. It captures a deep-copied evidence snapshot and moves the nonconformance to `DISPOSITION_PENDING`.
- Supported proposed outcomes are `RELEASE`, `REWORK`, `SCRAP`, `RETURN_TO_SUPPLIER`, and `HOLD`.
- Only one proposal may be pending approval for a nonconformance at a time. Rejected proposals remain in history and a subsequent proposal can be submitted after reassessment.
- The service leaves commit and rollback to its caller and does not independently approve a proposal or release a quality hold.

The human decision service accepts only `APPROVED` or `REJECTED` decisions from the assigned reviewer. At decision time it locks the nonconformance, disposition, approval request, and reviewer assignment; rechecks that the reviewer is an active human membership with an active user account and facility-effective approval permission; and prevents proposer self-approval. AutoUser and other service principals cannot decide. The service records an `ApprovalDecision`, completes the assignment and request, updates disposition/nonconformance lifecycle state, and writes audit events. Rejection returns the nonconformance to `UNDER_REVIEW` while retaining the active hold. Approval of a `RELEASE` disposition releases the active quality hold and records the release actor, timestamp, reason, and disposition reference. Other approved disposition outcomes do not release the hold.

Proposal and decision services both leave commit/rollback to the caller. Authenticated API routes now expose proposal creation and human decisions under `/api/v1/quality`: `POST /nonconformances/{nonconformance_id}/dispositions` and `POST /dispositions/{disposition_id}/decision`. Proposal authorization resolves the tenant-scoped nonconformance and batch facility before checking `quality.dispositions.propose`. The decision service derives reviewer identity from the authenticated principal and rechecks assignment, active membership, human-user status, and facility-effective approval permission. Request schemas reject unexpected fields, including client-supplied actor identities. API write handlers commit successful operations and roll back service, authorization, and unexpected failures, translating service errors to HTTP 404, 403, or 409 responses. The AI agent is not an approver; AutoUser is restricted to proposing.

### Database migration and environment isolation

The quality-disposition resubmission change is implemented by Alembic revision `9b7d4e2c1a60`. PostgreSQL enforces at most one `PENDING_APPROVAL` disposition per organization/nonconformance pair through a partial unique index; rejected proposals remain historical records. The supporting composite unique constraint required by the quality-hold foreign key remains intact.

Alembic database targeting is explicit: `-x database=application` selects the application database and `-x database=test` selects the dedicated test database. Both database names are centralized in application settings, and integration fixtures use the configured test database name. Migrations and schema changes use the migration role; the application uses a restricted runtime role.

The backend verification after API commit `d34218e` completed with **497 passing tests**, including eight PostgreSQL integration tests: four AutoUser provisioning tests, two partial-index/uniqueness tests, and two human approval/rejection lifecycle tests. Ruff checks passed, all 139 Python files passed formatting checks, and Alembic reported the single head `9b7d4e2c1a60`.

The PostgreSQL-backed human decision tests exercise both approval and rejection against persisted organization, membership, role/permission, approval policy, batch, inspection, nonconformance, hold, and proposal records. They verify decision, assignment, request, disposition, nonconformance, hold, and audit-event lifecycle persistence. The integration fixture uses the dedicated test database and caller-owned rollback-only transactions.

### Sample Number investigation API — Stage 7.2.2

Commit `5430e7a` adds the authenticated read endpoint `GET /api/v1/quality/samples/{sample_number}/investigation`. The endpoint accepts the human-readable Sample Number, resolves it through the organization-scoped `BusinessObjectReference`, derives the associated production batch and facility, and requires `quality.inspections.read` at that facility. It returns a typed investigation aggregate containing sample and frozen requirement snapshots, batch/product/facility/inspection-plan context, ordered measurements, nonconformance and hold details, disposition history, approval request/assignment history, and explicit evidence gaps.

The route uses the authenticated principal's organization context, does not accept tenant or actor identity from the client, and does not commit a write transaction on successful reads. Unknown/cross-organization samples are returned as not found. Future agent tools must call this authorized application boundary; the LLM has no direct database access. COA content remains unavailable and is explicitly represented as an evidence gap rather than inferred.

### Authenticated React Sample Investigation experience — Stage 7.3

Commit `4234e30` completes the session-aware React header for the read-only Sample Investigation screen. The frontend calls `GET /api/v1/auth/session` on initial load. The endpoint validates the backend-managed `ef_session` cookie using the authenticated principal and returns only the authenticated user's display name/email and organization code/name; it does not expose tokens, session identifiers, or OIDC claims. An unauthenticated request returns HTTP 401.

The React application displays a session-checking state, then either the authenticated user and organization or the Microsoft sign-in link. Session verification failures are shown as an error. Authentication continues to use the existing Entra OIDC callback and HttpOnly backend session cookie; no MSAL flow, browser token storage, or second session mechanism was introduced. The Sample Investigation UI remains read-only and uses the authorized quality API for evidence retrieval.

## AI design principles

- AI recommendations must be grounded in available business evidence.
- Retrieval and tools must enforce application authorization.
- The LLM must not receive unrestricted database access.
- Business rules remain deterministic and are enforced by application services, not delegated to an LLM.
- AI may investigate and recommend; human approval governs consequential business actions.
- AI outputs and relevant execution metadata must be observable.
- A quality hold must not be released solely because an AI system recommends release; the authorized approval workflow must govern that action.

## Current Release 1 boundary

The current implementation provides the Quality Inspection service and authenticated, tenant- and facility-aware API, Sample Number generation and investigation retrieval API, quality disposition proposal and human decision APIs, approval-controlled quality-hold release for approved `RELEASE` dispositions, PostgreSQL resubmission constraint, and explicit migration targeting for application/test databases. The read-only MQT Sample Investigation frontend and authenticated session integration are implemented. LLM orchestration, document RAG, additional business-team frontend workflows, deployment, observability, and the complete end-to-end agent demonstration remain subsequent Release 1 work.

Latest verification after frontend/session commit `4234e30`: backend **504 passed, 9 skipped**, Ruff passed; frontend **20 tests passed**, ESLint passed, and TypeScript/Vite production build passed. The prior Stage 7.2.2 backend verification after commit `5430e7a` recorded 510 tests passed with PostgreSQL integration enabled and Alembic head `9b7d4e2c1a60`. Stage 7.3 introduced no schema changes.

This overview will be refined as releases are implemented and deployed.
