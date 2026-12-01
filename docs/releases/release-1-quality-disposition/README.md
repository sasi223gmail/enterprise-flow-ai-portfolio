# Release 1 — AI-Assisted Manufacturing Quality Disposition

**Business team:** Quality  
**Status:** In development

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

## Quality Team Assistant

The conversational assistant is intended to answer questions such as:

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

### Verification status

Developer verification for the current backend foundation:

- 429 tests passed in the full backend pytest suite.
- All Ruff checks passed.
- Three focused health-endpoint tests passed, covering liveness, successful database readiness, and the HTTP 503 response when the database is unavailable.
- Live local requests to both `/health` and `/health/ready` returned HTTP 200 while the Portfolio PostgreSQL service was running.
- The initial application-schema migration was applied successfully to the local Portfolio database: eight application schemas and 58 application tables were verified.
- Runtime and migration database-role connection and permission checks passed.

The HTTP-level tests use dependency overrides and mocked database sessions for health endpoint behavior. The live readiness request separately verified an actual PostgreSQL connection and `SELECT 1` through the runtime application role. PostgreSQL-backed transaction, row-lock, and atomic persistence behavior for Quality Inspection remains outstanding.

## Remaining Release 1 work

- PostgreSQL-backed persistence and concurrency integration tests.
- AI/RAG investigation grounded in authorized quality and document evidence.
- Human disposition recommendation and approval integration.
- Quality-hold release through the approved deterministic workflow only.
- Deployment, observability, and end-to-end demonstration.

## Demonstration

The end-to-end scenario, screenshots, architecture details, evaluation results, and deployment information will be added after implementation and verification.
