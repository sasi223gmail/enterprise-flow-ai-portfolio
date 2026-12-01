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

The HTTP-level tests currently verify route contracts and behavior using dependency overrides and mocked service/authorization boundaries. PostgreSQL-backed integration tests for persisted transaction atomicity, concurrent access, and actual row-lock behavior remain outstanding. The initial application-schema migration has been applied to the local Portfolio database. Subsequent schema changes remain subject to migration generation, review, and explicit approval.

## AI design principles

- AI recommendations must be grounded in available business evidence.
- Retrieval and tools must enforce application authorization.
- The LLM must not receive unrestricted database access.
- Business rules remain deterministic and are enforced by application services, not delegated to an LLM.
- AI may investigate and recommend; human approval governs consequential business actions.
- AI outputs and relevant execution metadata must be observable.
- A quality hold must not be released solely because an AI system recommends release; the authorized approval workflow must govern that action.

## Current Release 1 boundary

The current implementation provides the Quality Inspection service and its authenticated, tenant- and facility-aware API foundation. Evidence retrieval, AI investigation, human disposition approval integration, deployment, and end-to-end demonstration remain subsequent Release 1 work.

This overview will be refined as releases are implemented and deployed.
