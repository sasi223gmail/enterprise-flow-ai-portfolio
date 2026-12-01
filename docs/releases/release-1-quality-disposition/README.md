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

### Verification status

Developer-reported local verification after Stage 4.20.2.4:

- 11 Quality API HTTP-level tests passed.
- 426 tests passed in the full backend suite.
- Ruff checks passed.
- Python compilation checks passed.
- `git diff --check` passed for the router-test changes except for a reported extra blank line at end of `test_quality_api.py`; this is a cosmetic cleanup item.

The API tests cover successful start, measurement recording, and inspection reads; principal-derived tenant and membership context; tenant-safe missing-resource responses; permission denial; service error mapping; client-supplied result-code rejection; read-without-lock behavior; authentication; CSRF validation; and write transaction commit/rollback behavior.

These HTTP-level tests use dependency overrides and mocked application-service/authorization boundaries. PostgreSQL-backed transaction, row-lock, and atomic persistence behavior has not yet been verified by dedicated database integration tests. The Portfolio database has not had application migrations generated or applied as part of this stage.

## Remaining Release 1 work

- PostgreSQL-backed persistence and concurrency integration tests.
- AI/RAG investigation grounded in authorized quality and document evidence.
- Human disposition recommendation and approval integration.
- Quality-hold release through the approved deterministic workflow only.
- Deployment, observability, and end-to-end demonstration.

## Demonstration

The end-to-end scenario, screenshots, architecture details, evaluation results, and deployment information will be added after implementation and verification.
