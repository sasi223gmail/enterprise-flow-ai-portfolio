# Stage 9 — MQT Quality-Document RAG Requirements and Design

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Stage:** 9 — Retrieval-Augmented Generation (RAG) foundation  
**Status:** Design decisions approved; implementation and database readiness are tracked separately  
**Scope:** MQT quality documents only

## 1. Purpose and business outcome

Stage 9 establishes a controlled, evidence-grounded retrieval capability for Manufacturing Quality (MQT). It allows authorized users and the Quality Team Assistant to find relevant, approved quality-document evidence while preserving tenant boundaries, document-version traceability, human governance, and deterministic MQT business rules.

The initial RAG corpus is deliberately limited to MQT quality documents. It is not a general enterprise knowledge search service and must not retrieve finance, procurement, HR, or unrelated business documents.

Example questions include:

- Which approved product specification defines the moisture and viscosity requirements for this product?
- Which customer-specific quality requirements apply to this product and customer?
- Which approved procedure describes the test method?
- Which approved source and page/section support the answer?

RAG provides source discovery and evidence. It does not make or override product-quality decisions.

## 2. Approved technology foundation

| Concern | Approved direction |
|---|---|
| Vector storage | PostgreSQL with pgvector |
| Embedding provider | Gemini, behind a provider-neutral adapter |
| Embedding model | `gemini-embedding-2` |
| Embedding dimensions | Exactly 768 |
| Initial corpus | MQT quality documents only |
| Chunk lifecycle | Versioned and immutable after successful creation |
| Document governance | Explicit human approval for the exact source version/chunk set |
| Retrieval | Tenant-authorized, approval-aware, provenance-preserving |

The embedding adapter must validate that every returned vector has exactly 768 finite numeric values. It must reject an incorrect dimension; it must not truncate, pad, or silently coerce a vector to fit the configured dimension.

The provider-neutral embedding contract separates application services from Gemini-specific SDK details. Unit tests use controlled mocks; a passing mock-based test suite is not evidence that a live Gemini API call has been exercised.

The pgvector extension and database migration readiness remain subject to the separately requested read-only database verification. Do not install extensions, alter databases, or run migrations until the required database evidence has been reviewed and the user explicitly approves the operation.

## 3. Document and chunk eligibility

A retrieval source is tied to an exact organization, document, document version, extraction, and chunk set. A logical document name alone is not sufficient to identify an eligible source.

A chunk set may enter processing only when its exact source is eligible:

- The document belongs to the requested organization and is active.
- The referenced document version belongs to that document and is available.
- The referenced extraction belongs to that exact document version and has succeeded.
- The chunk set is in the appropriate lifecycle state.

The chunk-set lifecycle is:

| State | Meaning |
|---|---|
| `PENDING` | Created and awaiting processing |
| `PROCESSING` | Chunk generation/embedding work is in progress |
| `CHUNKED` | A complete, non-empty chunk set has been persisted successfully |
| `FAILED` | Processing failed; the set is not partially searchable |
| `CANCELLED` | Processing was cancelled |

A chunk set is eligible for human approval only after it reaches `CHUNKED` with a positive chunk count and its exact source remains eligible.

Processing must be idempotent. A failed or incomplete extraction/embedding operation must not expose a partially searchable set. Chunk records retain ordinal, content hash, page range, section path, and relevant metadata. Once created, chunks are immutable by application-service contract; a changed source version or changed chunking strategy produces a distinct versioned chunk set rather than silently rewriting prior chunks.

Retired, superseded, revoked, unavailable, unapproved, failed, or otherwise ineligible sources must not be returned by retrieval.

## 4. Human retrieval governance

Approval is explicit and applies to the exact document version and exact chunk set. Upload, extraction, successful chunking, or embedding does not imply approval.

The governance decision history is append-only:

- `APPROVED` makes an otherwise eligible chunk set available to retrieval.
- `REVOKED` removes that chunk set from future retrieval eligibility.
- A later re-approval appends a new `APPROVED` event; it does not edit or delete earlier events.
- Each event has a monotonically increasing decision sequence within its chunk set.
- The chunk-set parent is locked while allocating a new decision sequence so concurrent decisions cannot allocate the same sequence.
- Revocation requires a nonblank reason.
- Revocation remains possible even if the source document/version has become ineligible, so that an old approval can be explicitly withdrawn.
- A duplicate approval while the latest decision is already `APPROVED` is rejected.
- Revocation is rejected unless the latest decision is `APPROVED`.

The latest decision determines the governance state: latest `APPROVED` means approved; latest `REVOKED` or no decision means not approved. Historical events remain available for audit.

### 4.1 Authorization requirements

The initial release uses organization-level authorization because the current chunk-set ownership model does not establish a document-to-facility ownership rule. Facility-level document authorization is deferred until that business ownership rule is explicitly designed.

Two independent permissions are defined in the central permission catalogue:

- `documents.rag.approve`
- `documents.rag.revoke`

Neither permission is to be granted automatically to AutoUser. Approval and revocation are human governance actions.

An authorized actor must satisfy all of the following:

- Have an active organization membership in the chunk set's organization.
- Be a human membership (`user_id` present and `service_principal_id` absent).
- Have an associated active user account.
- Have an active role assignment and active role with the required permission.
- Have an organization-level assignment for this initial design (`facility_id IS NULL`).

A service principal, including AutoUser, cannot approve or revoke a retrieval source. A user from another organization, an inactive membership, an inactive user, or a user without the required active permission must be rejected.

The central catalogue definitions alone do not prove that corresponding Permission rows have been provisioned in the database. The permission provisioning mechanism for human role permissions must be verified before governance authorization is considered complete. Do not grant the permissions to roles automatically as part of catalogue registration.

### 4.2 Transaction ownership and audit

Governance services flush records but do not commit or roll back. Transaction ownership belongs to the calling application/API boundary. Authorization must be rechecked at the point of the approval or revocation operation. Decision history must not be updated or deleted.

## 5. Retrieval authorization and security

Retrieval must enforce eligibility and authorization as part of the database retrieval operation, not only in prompt instructions and not only by filtering an already-returned vector result set.

Before any document content can be used as evidence, retrieval must enforce:

1. Authenticated organization/tenant scope.
2. The caller's applicable authorization to access the requested quality information.
3. Exact document/version/extraction/chunk-set relationships.
4. Current document and version eligibility.
5. A latest retrieval decision of `APPROVED`.
6. Successful, complete chunk-set processing.
7. Any applicable product/customer/document scope constraints.

The retrieval path must not leak the existence or content of another organization's documents. A vector similarity score is not an authorization decision.

Document text, OCR output, embedded instructions, metadata, and retrieved passages are untrusted input. Prompt-injection content in a document must never override system instructions, authorization, tool restrictions, or business rules. Retrieved text is evidence to be quoted or summarized, not executable instructions.

The LLM must not receive unrestricted database access. It must use authorized application services and typed tools.

## 6. Evidence-grounded answer requirements

The assistant must:

- Ground quality-document claims in retrieved, approved evidence.
- Cite the supporting document and preserve page/section provenance where available.
- Distinguish source facts from interpretation.
- State when evidence is missing, ambiguous, conflicting, or insufficient.
- Avoid inventing test limits, measurements, product facts, customer requirements, or document content.
- Avoid presenting an unapproved or revoked source as authoritative.
- Respect tenant and user authorization on every retrieval request.

RAG is advisory evidence retrieval. It must not independently approve specifications, determine batch disposition, release a quality hold, or make a production release decision.

## 7. MQT product tests, specifications, samples, and COA requirements

This section records the MQT business clarification made during Stage 9 design. It is a domain requirement that RAG must respect; it does not authorize changing the existing MQT schema or implementation without a separate design and implementation review.

### 7.1 One test definition; no customer duplicate

A product has one definition for a given test (for example, Viscosity). A customer-specific specification does not create a second Viscosity test for that product.

Organization/product specifications and customer/product specifications may both contain requirements for the same test. They are separate specification sources associated with the same test definition. The system must not duplicate the test merely because a customer has its own specification document or limit.

For production planned for a specific customer, the applicable product and customer requirements must be identified before production begins so Production and Quality teams know the tests and acceptance requirements the product must meet.

The existing MQT rule remains in force: internal/organization requirements are mandatory; customer requirements supplement them and may tighten overlapping acceptance criteria, but may not replace or loosen mandatory internal controls. If requirements conflict or cannot be reconciled under the approved deterministic rules, the system must not silently choose a winner; the conflict requires formal resolution before production release.

RAG may locate and explain the approved source documents and show their provenance. Deterministic MQT business logic, not the LLM, resolves applicable requirements and validates acceptance criteria.

### 7.2 Test definition versus sample/execution

A test definition, a specification, a test execution, and a sample measurement are different concepts:

- **Test definition:** The reusable identity of the test for the product. It is not duplicated for customer-specific requirements.
- **Specification:** The approved acceptance criteria and method/source applicable to the test.
- **Test execution:** A quality activity that performs the test against a batch/inspection context.
- **Sample:** An individual sample collected for a test execution.
- **Measurement/result:** The recorded outcome for an individual sample.

Quality may request multiple tests or samples when required by the inspection plan, production conditions, investigation, or quality judgment. Multiple sample measurements can exist for the same test and batch. This does not create duplicate product test definitions.

Sampling remains subject to the existing MQT control: sampling is permitted only after the production batch is `PRODUCTION_RELEASED` and the inspection plan is `ACTIVE`. Failed measurements follow the existing nonconformance/quality-hold and disposition lifecycle; they do not automatically trigger a repeat test or sample.

### 7.3 COA presentation

The customer-facing COA must not duplicate a test because it appears in both organization and customer specification sources, and it must not create a separate COA test row for every sample.

The COA displays each applicable test once, with the agreed acceptance criteria and the approved reportable result. Individual sample measurements and their history remain traceable in the internal quality records. The reportable-result rule (for example, whether a particular test reports a selected result, a range, or another approved representation) must be defined by the applicable test/procedure/business requirement; the system must not assume that averaging or selecting the latest sample is universally correct.

The previously approved COA presentation direction remains one product section per shipment, with applicable test lines consolidated and traceable to contributing batch results. COA generation must use verified quality records and approved reporting rules; it must not invent missing COA evidence.

## 8. Design boundaries and non-goals

Stage 9 does not authorize:

- General-purpose RAG across all enterprise domains.
- Automatic document approval.
- AI-based acceptance-limit conflict resolution.
- AI-based measurement evaluation or disposition.
- Autonomous quality-hold release or batch release.
- Retrieval of unapproved, revoked, superseded, failed, or cross-tenant documents.
- Automatic granting of RAG permissions to AutoUser or human roles.
- Facility-level document authorization before document/facility ownership is defined.
- Silent mutation of approved document versions, chunk sets, or governance history.
- Database extension installation or schema migration before database readiness evidence and explicit approval.

## 9. Acceptance criteria

Stage 9 is acceptable when the implementation demonstrates all of the following:

### Embeddings and chunk processing
- Gemini is accessed only through the provider-neutral embedding contract.
- Model configuration is `gemini-embedding-2` with exactly 768 dimensions.
- Invalid, non-finite, or wrong-dimension vectors are rejected.
- Chunk processing is versioned and idempotent.
- Failed or incomplete processing produces no searchable partial set.
- Exact source document/version/extraction eligibility is checked before processing and approval.

### Governance and authorization
- Only a human with active organization membership, active user, active role assignment/role, and the correct permission can approve or revoke.
- Organization scope is enforced.
- AutoUser/service principals cannot approve or revoke.
- Approval requires a successfully chunked, non-empty, eligible source.
- Revocation requires a reason and can withdraw an old approval even when the source is no longer otherwise eligible.
- Decisions are append-only and correctly sequenced under concurrent operations.
- Human permission records are provisioned through the approved permission-provisioning path; no automatic role grants are introduced.

### Retrieval and answer quality
- Database retrieval filters to currently approved, eligible chunk sets within the caller's authorized tenant/scope.
- Revoked and superseded sources are excluded from new retrieval.
- Page/section provenance is preserved and cited.
- Prompt-injection content in documents cannot override instructions or authorization.
- Missing or conflicting evidence is disclosed; no facts, limits, or measurements are invented.
- The LLM has no direct unrestricted database access.

### MQT alignment
- Customer requirements do not create duplicate test definitions.
- Production planning identifies applicable tests and criteria before production begins.
- Multiple samples/executions can be recorded against one test definition.
- Failed results follow the existing disposition workflow.
- COA displays each applicable test once and uses an explicitly approved reporting rule.

## 10. Open verification gates

The following are verification tasks, not permission to make changes:

1. Review the user-provided read-only DBeaver results for PostgreSQL version, pgvector availability/installation, and current Alembic revision before proposing a migration.
2. Verify how central permission catalogue entries are provisioned as database Permission records for human role assignments.
3. Add focused authorization tests that exercise the actual governance authorization query/helper rather than mocking the entire authorization boundary.
4. Verify database locking behavior and exact composite foreign-key constraints against PostgreSQL before relying on them for concurrency/integrity guarantees.
5. Validate the production-order test-plan and COA requirements against the existing MQT entity inventory before proposing schema changes.

Until these gates are resolved, do not claim the full RAG retrieval path or production database readiness is complete.

## 11. Decision summary

Approved Stage 9 direction:

- PostgreSQL + pgvector.
- Gemini embeddings through a provider-neutral adapter.
- `gemini-embedding-2`, exactly 768 dimensions.
- MQT quality-document-only initial scope.
- Explicit human approval and revocation for exact versioned chunk sets.
- Versioned, immutable chunk lifecycle with no partial searchability.
- Tenant-scoped authorization and approval-aware retrieval.
- Page/section provenance, prompt-injection defenses, and evidence-grounded answers.
- Deterministic MQT rules remain authoritative for specifications, test requirements, measurements, disposition, release, and COA.
- One product test definition per test; customer requirements do not duplicate tests; Quality may record multiple samples/executions; COA displays each test once under approved reporting rules.

This document records requirements and design decisions. Implementation status, test evidence, database migration state, and deployment readiness must be reported separately against the exact commit and environment verified.
