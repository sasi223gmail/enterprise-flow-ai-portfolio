# EnterpriseFlow AI — Architecture Overview

## Architecture direction

EnterpriseFlow AI is designed as a modular enterprise application with AI capabilities integrated into controlled business workflows.

The architecture separates business rules, application services, data access, AI orchestration, and user interaction. The current backend is a modular monolith: domain capabilities are organized into modules and exposed through a FastAPI application rather than independently deployed microservices.

## High-level components

1. **User experience:** React and TypeScript interfaces for business teams (planned).
2. **Application API:** Python and FastAPI REST services under the versioned `/api/v1` prefix.
3. **Business domain:** Manufacturing quality, batch traceability, finance, and document workflows.
4. **Data platform:** PostgreSQL and controlled document storage.
5. **AI services:** LLM orchestration, RAG, retrieval, and authorized application tools.
6. **Governance:** Authentication, authorization, human approval, audit, evaluation, and observability.
7. **Cloud platform:** Microsoft Azure.

## Implemented backend foundation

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
- The service leaves commit and rollback to its caller and does not independently approve a proposal or release a quality hold.

This is currently a service-layer capability. Public proposal/decision routes, human approval/rejection processing, decision-time authorization rechecks, and the controlled quality-hold release operation are not yet implemented. The AI agent is not an approver; AutoUser is restricted to proposing.

The HTTP-level tests currently verify route contracts and behavior using dependency overrides and mocked service/authorization boundaries. The quality disposition service has 24 focused unit tests. The full backend suite passed 472 tests with the PostgreSQL integration flag enabled; those database-backed tests currently cover AutoUser provisioning, not quality disposition proposal persistence or concurrency. PostgreSQL-backed integration coverage for the disposition service remains outstanding.

The initial application-schema migration has been applied to the local Portfolio database. The quality disposition service implementation did not require a schema migration. Subsequent schema changes remain subject to migration generation, review, and explicit approval.

## AI design principles

- AI recommendations must be grounded in available business evidence.
- Retrieval and tools must enforce application authorization.
- The LLM must not receive unrestricted database access.
- Business rules remain deterministic and are enforced by application services, not delegated to an LLM.
- AI may investigate and recommend; human approval governs consequential business actions.
- AI outputs and relevant execution metadata must be observable.
- A quality hold must not be released solely because an AI system recommends release; the authorized approval workflow must govern that action.

## Current Release 1 boundary

The current implementation provides the Quality Inspection service and its authenticated, tenant- and facility-aware API foundation, plus the quality disposition proposal service and pending human-approval handoff. Evidence retrieval, AI investigation, the human approval/rejection decision path, controlled quality-hold release, disposition API routes, deployment, and end-to-end demonstration remain subsequent Release 1 work.

This overview will be refined as releases are implemented and deployed.
