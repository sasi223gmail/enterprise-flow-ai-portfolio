# Governed MQT Quality-Document Retrieval — MQT Quality-Document RAG Requirements and Design

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Capability:** Governed MQT Quality-Document Retrieval  
**Status:** Design decisions approved; implementation and database readiness are tracked separately  
**Scope:** MQT quality documents only

## 1. Purpose and business outcome

Governed MQT Quality-Document Retrieval establishes a controlled, evidence-grounded retrieval capability for Manufacturing Quality (MQT). It allows authorized users and the Quality Team Agent to find relevant, approved quality-document evidence while preserving tenant boundaries, document-version traceability, human governance, and deterministic MQT business rules.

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

The pgvector extension installation and Governed MQT Quality-Document Retrieval.5 schema migration were separately reviewed and explicitly approved. Both the application and test databases have now been migrated to Alembic head and verified; see the Governed MQT Quality-Document Retrieval.5 database evidence below. Any future database operation still requires its own review and explicit approval.

### 2.1 Governed MQT Quality-Document Retrieval.5 — vector-column implementation evidence

**Code status:** Implemented and pushed to `feature/stage-9-rag-mqt-quality` in commit `d3616b8` (`Add pgvector embedding storage for document chunks`, 2026-12-04).

The committed implementation:
- Adds `pgvector>=0.4.2` as a runtime project dependency.
- Maps a nullable `VECTOR(768)` column named `embedding` on `documents.document_chunks` through the `DocumentChunk` ORM model.
- Adds Alembic revision `e91c4a72b603`, with parent revision `d6a2c9f41b73`, to add the nullable vector column; downgrade removes that column.
- Deliberately does not create the PostgreSQL `vector` extension. Extension installation is a separate database operation and is not included in this code change.

**Validation reported for the implementation commit:** focused document RAG model tests: 11 passed; Ruff: all checks passed; full backend suite: 606 passed, 9 skipped.

**Database status — verified 2026-12-04:** The user separately approved installation of the PostgreSQL `vector` extension in both target databases and execution of the Alembic migrations. The extension version is `0.8.7` in both databases. The application database (`enterpriseflow_portfolio_db`) and test database (`enterpriseflow_portfolio_test_db`) both report Alembic revision `e91c4a72b603`. Read-only verification in each database confirmed that `documents.document_chunks.embedding` exists as PostgreSQL type `vector` (`USER-DEFINED` in `information_schema.columns`) and is nullable. The application database advanced from `d6a2c9f41b73`; the test database advanced from `9b7d4e2c1a60` through `8a1ebe2f3624`, `b31f9a6d2e40`, and `d6a2c9f41b73` to `e91c4a72b603`. No database reset or revision stamping was performed. This confirms the Governed MQT Quality-Document Retrieval.5 extension and migration readiness for these two environments only; it does not establish deployment readiness or prove that embedding vectors have been generated.

### 2.2 Governed MQT Quality-Document Retrieval.6 — embedding generation and persistence design

**Design status:** Finalized and approved on 2026-12-04. Application implementation, validation, and the Governed MQT Quality-Document Retrieval.6 database migration are complete for the two local portfolio databases described below. These results do not establish deployment readiness.

Governed MQT Quality-Document Retrieval.6 separates chunk creation from embedding generation. The existing `DocumentChunkSet.status` lifecycle remains the chunk-processing lifecycle. A separate `embedding_status` lifecycle tracks vector generation and persistence:

| Embedding state | Meaning |
|---|---|
| `PENDING` | The chunk set is ready for embedding; no completed embedding set exists |
| `PROCESSING` | A worker holds a valid embedding claim and lease |
| `EMBEDDED` | Every persisted chunk has one validated vector and the embedding metadata is complete |
| `FAILED` | The latest attempt failed; a controlled retry may be made |

The chunk lifecycle and embedding lifecycle are independent. `CHUNKED` means the complete non-empty text chunk set is persisted; it does not mean vectors exist. `EMBEDDED` is required before human retrieval approval. Neither state grants approval.

#### 2.2.1 Approved model fields

Retain the existing embedding metadata on `DocumentChunkSet`: `embedding_provider`, `embedding_model`, `embedding_dimensions`, and `embedding_task_type`. Add the following fields to `documents.document_chunk_sets` in the future Governed MQT Quality-Document Retrieval.6 migration:

| Field | Type | Purpose |
|---|---|---|
| `embedding_status` | VARCHAR(20) | PENDING, PROCESSING, EMBEDDED, or FAILED; new chunk sets default to PENDING |
| `embedding_started_at` | TIMESTAMPTZ, nullable | Start time of the latest attempt |
| `embedding_completed_at` | TIMESTAMPTZ, nullable | Terminal time of the latest attempt, whether successful or failed |
| `embedding_error_code` | VARCHAR(100), nullable | Sanitized machine-readable failure code |
| `embedding_error_message` | TEXT, nullable | Sanitized diagnostic; must not expose credentials or sensitive provider payloads |
| `embedding_attempt_count` | INTEGER | Nonnegative count of claimed attempts; starts at zero |
| `embedding_claim_token` | UUID, nullable | Identifies the worker that owns the current attempt |
| `embedding_lease_expires_at` | TIMESTAMPTZ, nullable | Expiry of the current worker claim, enabling crash recovery |

The future migration must include checks for valid status values, nonnegative attempt count, and consistent claim/lease state. PROCESSING requires both a claim token and lease expiry; non-processing states must clear both. EMBEDDED requires completion time and complete embedding metadata. The database constraints cannot by themselves prove that every child chunk has a vector; that all-chunks invariant is enforced and tested by the persistence service. The existing `DocumentChunk.embedding` remains nullable `VECTOR(768)`; no dimension change is approved.

#### 2.2.2 Claim, generation, and persistence protocol

Embedding work must not hold a database transaction open while calling Gemini:

1. **Claim:** In a short transaction, lock the chunk-set row; require `status = CHUNKED`; verify exact source eligibility and chunk-count consistency; reject a valid unexpired claim; then set PROCESSING, issue a fresh claim token and lease, set the latest start time, increment the attempt count, and clear prior attempt errors. Commit the claim before provider calls.
2. **Generate:** Read the immutable chunks in ordinal order and retain their identities and content hashes. Call the provider outside the transaction, sequentially for the initial implementation. Renew the lease between provider calls using a short transaction and verify continued claim ownership. Generate one `RETRIEVAL_DOCUMENT` embedding per chunk.
3. **Validate:** Before any vector write, require exactly one response per chunk; validate 768 dimensions, finite numeric values, and consistent provider/model metadata across the complete set. Do not truncate, pad, or silently repair vectors.
4. **Persist:** In a new transaction, lock the chunk set; verify the claim token and unexpired lease; revalidate source eligibility, chunk count, chunk identities, and content hashes; reject unexpected pre-existing partial vectors. Persist every vector and the set-level metadata atomically, mark EMBEDDED, set the terminal timestamp, clear errors and claim/lease fields, and flush. The caller owns the commit.

No vectors are written during generation. A partial or failed generation must never produce a searchable or approvable partial set. If persistence fails, the transaction must roll back all vector writes and the completion transition.

#### 2.2.3 Concurrency, retry, and failure rules

- A second worker cannot claim a set with a valid unexpired lease.
- A FAILED set may be retried. A PROCESSING set may be reclaimed only after its lease expires; reclaiming issues a new token and increments the attempt count.
- Every renewal, failure update, and completion must verify the current claim token. A stale worker cannot update state or persist vectors after another worker has reclaimed the set.
- Provider timeout/unavailability, malformed response, wrong dimensions, non-finite values, or incomplete response count fails the attempt. Store a sanitized error code/message, terminal timestamp, clear claim/lease, and permit controlled retry.
- A crash after provider generation but before persistence may cause generation to be repeated. The guarantee is idempotent database state, not exactly-once external API execution.
- If unexpected partial vectors are discovered, raise an integrity conflict; do not silently overwrite or repair them.
- An already EMBEDDED set is an idempotent no-op/result, not a reason to regenerate vectors.

#### 2.2.4 Provider and service boundaries

Reuse the existing provider-neutral `EmbeddingGateway`, `EmbeddingRequest`, `EmbeddingResponse`, `EmbeddingTaskType.RETRIEVAL_DOCUMENT`, Gemini adapter, and provider factory. The initial implementation processes chunks sequentially and makes one gateway request per chunk. Batching, parallel generation, query embeddings, vector retrieval, chatbot answer generation, and live Gemini API tests are outside Governed MQT Quality-Document Retrieval.6.

The application-level embedding orchestration service owns claim/generate/validate/complete coordination. A dedicated persistence service validates and flushes the complete vector set without committing. The existing chunk lifecycle service remains responsible for chunk creation and completion; it must not be conflated with embedding state. No additional embedding table or orchestration framework is required.

#### 2.2.5 Governance dependency

A human approval operation must require all existing source eligibility and authorization conditions plus `DocumentChunkSet.status = CHUNKED` and `embedding_status = EMBEDDED`. Chunked-but-unembedded, PROCESSING, and FAILED sets cannot be approved. Revocation of a previously approved set remains available under the existing revocation rules. Retrieval must require current approval, source eligibility, and complete embedding state.

#### 2.2.6 Governed MQT Quality-Document Retrieval.6 implementation status

**Application code committed:** The Governed MQT Quality-Document Retrieval.6 application implementation and PostgreSQL integration test are present on `feature/stage-9-rag-mqt-quality`. The migration is revision `f3a91c6d8e20`, with parent `e91c4a72b603`.

Implemented application components:
- `document_embedding_service.py`: short claim transaction, five-minute lease, expired-claim recovery, tenant/source eligibility checks, sequential provider calls outside DB transactions, lease renewal between calls, response validation, sanitized failure recording, stale-token rejection, and final source/chunk revalidation.
- `document_embedding_persistence_service.py`: validates the complete vector set and persists all vectors plus set-level metadata in one transaction; it flushes but does not commit.
- `document_retrieval_governance_service.py`: retrieval approval now requires `embedding_status = EMBEDDED` in addition to the existing chunk/source/authorization gates.
- Tests added for orchestration, sequential generation, provider errors, wrong dimensions, non-finite values, provider/model consistency, claim/reclaim behavior, active-claim exclusion, stale-worker rejection, partial-vector detection, persisted content-hash integrity, atomic persistence validation, and governance rejection of PENDING/FAILED embedding sets. The model and governance tests were extended.

**Verification evidence reported by the user:** Ruff: all checks passed. Focused Governed MQT Quality-Document Retrieval.6 tests: 52 passed. Full backend suite: 637 passed, 9 skipped. PostgreSQL integration suite: 10 passed, including the new `test_document_embedding_persistence_postgres.py` test. The new test uses mock vectors (no live Gemini call), creates a tenant-scoped document/version/extraction/chunk-set fixture, calls the actual persistence service, verifies two 768-dimensional vectors and embedding metadata through PostgreSQL/pgvector, confirms the service does not commit, and verifies rollback removes the test records. These are user-reported local results, not CI or production deployment evidence.

**Database migration evidence — verified in both local portfolio databases:** Alembic revision `f3a91c6d8e20` (`Add the independent embedding lifecycle to document chunk sets`) follows `e91c4a72b603`. The additive migration adds eight lifecycle columns to `documents.document_chunk_sets` and lifecycle consistency constraints. The test database and application database both report `f3a91c6d8e20` as current/head. Read-only schema checks confirmed all eight lifecycle fields, the existing four embedding metadata fields, and the lifecycle constraints. The test database was additionally checked through the interactive `psql` prompt: the `vector` extension supports a temporary `VECTOR(768)` insert/read round-trip, `vector_dims` returned 768, and the embedding schema/revision were confirmed. No live Gemini request was made. These checks apply only to `enterpriseflow_portfolio_test_db` and `enterpriseflow_portfolio_db` on port 5433; the unrelated PostgreSQL service on port 5432 was not touched.

#### 2.2.6 Governed MQT Quality-Document Retrieval.6 acceptance tests

The implementation must include tests for lifecycle transitions; mocked provider success/failure; empty, incomplete, wrong-dimension, and non-finite responses; provider/model consistency; all-or-nothing vector persistence and rollback; idempotency; concurrent claims; lease renewal and expiry recovery; stale-worker rejection; source eligibility and organization scope; PostgreSQL pgvector round-trip; and governance rejection of unembedded sets. Use mocks for Gemini; do not require live API calls in automated tests.

**Approval boundary:** The application implementation and Governed MQT Quality-Document Retrieval.6 migration were separately approved and applied to the two named local portfolio databases. This evidence does not authorize applying the migration to any other environment or database.

## 3. Document and chunk eligibility

A retrieval source is tied to an exact organization, document, document version, extraction, and chunk set. A logical document name alone is not sufficient to identify an eligible source.

A chunk set may enter processing only when its exact source is eligible:

- The document belongs to the requested organization and is active.
- The referenced document version belongs to that document and is available.
- The referenced extraction belongs to that exact document version and has succeeded.
- The chunk set is in the appropriate lifecycle state.

Embedding generation repeats the exact-source eligibility check before claiming work and again before vector persistence. A source that becomes inactive, unavailable, or otherwise ineligible during provider processing cannot be completed as EMBEDDED.

The chunk-set lifecycle is:

| State | Meaning |
|---|---|
| `PENDING` | Created and awaiting chunk processing |
| `PROCESSING` | Chunk generation is in progress |
| `CHUNKED` | A complete, non-empty chunk set has been persisted successfully |
| `FAILED` | Chunk generation/persistence failed; the set is not eligible for approval or retrieval |
| `CANCELLED` | Chunk processing was cancelled |

Embedding has its own independent lifecycle on the chunk set; see Governed MQT Quality-Document Retrieval.6 in Section 2.2. A chunk set is eligible for human approval only after it reaches `CHUNKED` with a positive chunk count, reaches `embedding_status = EMBEDDED`, and its exact source remains eligible.

Chunk processing and embedding must be idempotent. A failed or incomplete operation must not expose a partially searchable set. Chunk records retain ordinal, content hash, page range, section path, and relevant metadata. Once created, chunks are immutable by application-service contract; a changed source version or changed chunking strategy produces a distinct versioned chunk set rather than silently rewriting prior chunks.

Retired, superseded, revoked, unavailable, unapproved, failed, or otherwise ineligible sources must not be returned by retrieval.

## 4. Human retrieval governance

Approval is explicit and applies to the exact document version and exact chunk set. Upload, extraction, successful chunking, or embedding does not imply approval. Approval requires a complete non-empty CHUNKED set whose independent embedding lifecycle is EMBEDDED, in addition to the exact-source eligibility and human authorization requirements.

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

Document retrieval governance supports organization-level and facility-level authorization. Each chunk set inherits its nullable `facility_id` from its source Document; callers cannot choose or override this scope.

Two independent permissions are defined in the central permission catalogue:

- `documents.rag.approve`
- `documents.rag.revoke`

Neither permission is to be granted automatically to AutoUser. Approval and revocation are human governance actions.

An authorized actor must satisfy all of the following:

- Have an active organization membership in the chunk set's organization.
- Be a human membership (`user_id` present and `service_principal_id` absent).
- Have an associated active user account.
- Have an active role assignment and active role with the required permission.
- For an organization-level document (`facility_id IS NULL`), have an organization-level role assignment (`facility_id IS NULL`).
- For a facility-level document, have either an organization-level role assignment or an assignment for that exact facility.

Approval, revocation, and retrieval must enforce the same organization/facility boundary. A role assignment for a different facility does not authorize access. A service principal, including AutoUser, cannot approve or revoke a retrieval source. A user from another organization, an inactive membership, an inactive user, or a user without the required active permission must be rejected.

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

The agent must:

- Ground quality-document claims in retrieved, approved evidence.
- Cite the supporting document and preserve page/section provenance where available.
- Distinguish source facts from interpretation.
- State when evidence is missing, ambiguous, conflicting, or insufficient.
- Avoid inventing test limits, measurements, product facts, customer requirements, or document content.
- Avoid presenting an unapproved or revoked source as authoritative.
- Respect tenant and user authorization on every retrieval request.

RAG is advisory evidence retrieval. It must not independently approve specifications, determine batch disposition, release a quality hold, or make a production release decision.

## 7. MQT product tests, specifications, samples, and COA requirements

This section records the MQT business clarification made during Governed MQT Quality-Document Retrieval design. It is a domain requirement that RAG must respect; it does not authorize changing the existing MQT schema or implementation without a separate design and implementation review.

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

## 8. Future O2C/MQT integration requirements — retained backlog

**Status:** Approved future business requirements; explicitly outside the current Governed MQT Quality-Document Retrieval MQT AI implementation scope.

The customer purchase-order-to-COA requirements below are retained so that later O2C/MQT integration does not lose the agreed business intent. They do not authorize implementation or schema changes in the current MQT AI workstream.

### 8.1 Customer, product, and document identity

- Northstar Chocolate Manufacturing Group is the manufacturer/tenant. Customers such as Acme Foods are Northstar's customers, not the manufacturer.
- Customer identifiers use the approved customer master convention, for example `CUST1001`.
- Product identifiers use the approved product master convention, for example `PROD1001`.
- A customer-product relationship has a stable key based on customer ID and product ID, for example `CUST1001_PROD1001`; do not use a mutable customer display name as the key.
- Customer purchase orders are distinct business objects and must not be conflated with Northstar's internal sales orders. The COA identifier includes the customer and purchase-order reference.
- Business document identifiers are human-readable business identifiers, separate from the internal UUID primary keys used by `Document`, `DocumentVersion`, `DocumentChunkSet`, and related records.
- Product specification document identifiers follow these approved formats:
  - Internal/Northstar product specification: `PROD1001-NORTHSTAR-0001`.
  - Customer-specific product specification: `PROD1001-CUST1001-0001`.
- Customer Certificate of Analysis (COA) identifiers follow this approved format: `COA-CUST1001-PO-2026-0001`.
- The sequence component is always exactly four decimal digits (`0001`, `0002`, `0003`, ...). Do not mix three-digit and four-digit sequences.
- Preserve the business document identifier across versions of the same logical document. Track each document version separately; a new version does not by itself create a new business document identifier.
- Preserve the exact segment order and identifier values in source documents, extraction artifacts, chunk metadata, and provenance references. Do not substitute synthetic labels such as `SYN-*` for these business identifiers.

### 8.2 End-to-end traceability

For a customer PO for a product, the future application should provide traceability across:

1. Customer and customer purchase order.
2. Customer-specific product specification for that customer and product.
3. Northstar's internal product specification for the product.
4. Production order associated with the relevant customer PO and product.
5. Production batch associated with the production order, product, and facility.
6. Quality inspection plan, test executions, samples, measurements, nonconformances, holds, and dispositions associated with the actual production batch.
7. Certificate of Analysis (COA) associated with the customer, customer PO, product, and production batch it certifies.
8. Shipment, delivery, and related commercial documents associated with the applicable customer PO and shipment.

A user opening a customer PO should be able to navigate to the applicable specifications, production records, batch-level quality evidence, and COA without manually attaching every document to every related business object.

### 8.3 Specification ownership and reuse

- Internal product specifications are Northstar-owned and associated with the product.
- Customer-specific product specifications are associated with the customer + product relationship.
- Customer requirements must not overwrite or mutate Northstar's internal product specification.
- Multiple customer POs may reuse the same applicable internal product specification.
- The same test definition must not be duplicated merely because both internal and customer-specific specifications contain acceptance criteria for it.
- Existing MQT rules remain authoritative: internal requirements are mandatory; customer requirements may supplement or tighten overlapping criteria but may not replace or loosen mandatory internal controls. Conflicts require formal resolution through deterministic business rules, not an LLM decision.

### 8.4 Document-to-business-object association

The approved future design is one dedicated document-to-business-object association table that reuses `platform.business_object_references`. The association should support the relevant business-object purposes, including:

- Customer.
- Customer purchase order.
- Product.
- Production batch.

For customer-specific product specifications, associate both the customer and product. For internal product specifications, associate the product. Batch quality evidence is associated with the production batch; the PO-to-batch relationship provides traceability back to the customer PO.

The association must preserve organization-scoped referential integrity and document/document-version context, support multiple business-object associations for a document where appropriate, and use restrictive deletion behavior consistent with existing document associations. Do not duplicate document binaries or copy the same document to every related record. Document discovery should traverse approved relationships while enforcing source-version, approval, tenant, and facility authorization.

### 8.5 COA and quality evidence

- Quality test definitions are product-level reusable definitions; customer requirements do not create duplicate tests.
- Multiple samples and test measurements may be recorded for the same test and production batch, subject to existing MQT sampling lifecycle controls.
- Failed results follow the existing nonconformance, hold, and disposition lifecycle.
- A COA displays each applicable test once, not once per specification source or sample.
- The COA uses an explicitly approved reportable-result rule for each applicable test. The system must not assume averaging, latest-value selection, or another aggregation universally.
- Individual sample measurements and their history remain traceable in internal quality records.
- COA content must be generated only from verified quality records and approved reporting rules; missing evidence must remain explicit.

### 8.6 Chatbot business-reference search identifiers

The Quality Team Agent and future business chatbots should accept human-readable business identifiers as search inputs. These identifiers are lookup keys, not authorization credentials. A successful identifier match must still pass organization, facility, document eligibility, and user-permission checks before associated records or document evidence are returned.

#### 8.6.1 Identifiers already defined in the repository

The following values and formats were cross-checked against `backend/scripts/seed_mqt_demo.py` and the MQT reference models on the `feature/stage-9-rag-mqt-quality` branch. They are defined by the seed implementation; unless the seed has been applied and independently verified in the target database, they must not be described as persisted records.

| Search entity | Business identifier or format | Repository evidence / qualification |
|---|---|---|
| Organization | `NORTHSTAR` | Organization code used by the MQT demo seed |
| Finished products | `NS-DARK-70`, `NS-MILK-45`, `NS-WHITE`, `NS-COCOA`, `NS-COUVERTURE`, `NS-CHIPS`, `NS-BLOCK`, `NS-DRINK` | Product codes in `PRODUCT_DATA`; each product also has a typed `PRODUCT` business-object reference |
| Production batches | `BAT-2026-000125` through `BAT-2026-000244` | Seed generates 120 batch numbers using six-digit sequence values |
| Northstar production orders | `NS-PO-0001` through `NS-PO-0120` | Seed-generated production-order references; these are not customer purchase-order numbers |
| Inspection plans | `NS-QC-{product_code}` | Seed-generated plan code, version `1.0`; for example, `NS-QC-NS-DARK-70` |
| Quality samples | `SMP-{batch_number}-{sequence}` | Seed passes this sample identifier to the inspection service; sequence is three digits, e.g. `SMP-BAT-2026-000125-001` |
| Measurement/test definitions | `MOISTURE_PCT`, `PARTICLE_SIZE`, `VISCOSITY`, `COLOR_VALUE` | Measurement codes in the seed's test definitions |
| Test methods | `LAB-{measurement_code}` | Method codes are included in the generated inspection-plan snapshot |
| Employees | `NS-EMP-001` onward | Employee numbers generated by the seed; exact count is determined by its employee fixture |

The seed also references existing organization facilities and creates/ensures `ATLANTA` and `CHICAGO` facility codes. Its execution requires an existing `MIAMI` facility. Facility codes can be useful search filters, but are not substitutes for organization-scoped facility UUIDs used for authorization.

#### 8.6.2 Approved document identifiers

The following human-readable document identifiers were explicitly approved for the MQT quality-document dataset and must be preserved exactly:

| Document | Approved business identifier |
|---|---|
| Internal/Northstar product specification | `PROD1001-NORTHSTAR-0001` |
| Customer-specific product specification | `PROD1001-CUST1001-0001` |
| Customer COA | `COA-CUST1001-PO-2026-0001` |

The sequence is exactly four decimal digits. These are approved identifier conventions/examples, not proof that corresponding Document records, source files, or database rows already exist. No `SYN-*` identifiers are approved.

#### 8.6.3 Search and resolution behavior

The chatbot search layer should support the business identifiers above as exact or normalized lookup terms, while retaining the original input for display and audit. Initial MQT quality-document search should prioritize:

1. Product code and product specification identifier.
2. Customer + product relationship and customer-specific specification identifier.
3. Production batch number and its production-order reference.
4. Sample identifier, inspection plan code/version, and measurement/test code.
5. COA business identifier and its customer purchase-order reference.

Resolution must use the organization-scoped `platform.business_object_references` mapping and the relevant typed MQT/document services. The typed MQT models enforce organization-scoped relationships for products, batches, inspections, and other business records. Do not search by an unscoped text match and then assume the result belongs to the caller.

For each identifier, distinguish:
- The human-readable business identifier (for example, `BAT-2026-000125`).
- The internal UUID primary key of its typed business record.
- The internal UUID of its `BusinessObjectReference`.
- Document business identifiers versus `Document.id`, `DocumentVersion.id`, `DocumentChunkSet.id`, and `DocumentChunk.id`.

Do not expose internal UUIDs as if they were business document numbers. Do not infer a business identifier from a UUID or generate a substitute when a lookup fails.

#### 8.6.4 Identifier gaps and safeguards

The repository review did not establish actual seeded customer master identifiers, customer purchase-order identifiers, shipment identifiers, persisted COA records, or persisted product-specification document records. The approved examples `CUST1001`, `PROD1001`, and the document identifiers above must not be treated as evidence that corresponding master or document records are loaded.

The MQT models contain human-readable `nonconformance_number` and `hold_number` fields, but this review did not establish their generated formats or actual values. Do not invent search examples for them; add their patterns only after verifying the authoritative generator or real synthetic records.

A production order (`NS-PO-0001`) is not a customer purchase order. The chatbot must maintain separate entity types and query paths for these two concepts. Similarly, a product code is not a product-specification document identifier, and a sample identifier is not an inspection UUID.

A seed-script definition is not a database inventory. Before claiming an identifier resolves to a live record, verify the seed application state or query through the authorized application service in the target environment. Never run the seed with `--apply` as part of chatbot search setup without separate explicit approval.

### 8.7 Scope boundary

These requirements are a future O2C/MQT integration backlog. The current priority remains completion of MQT quality-document AI/RAG. Do not start customer PO automation, shipment/invoicing workflows, COA automation, or broader O2C integration as part of Governed MQT Quality-Document Retrieval unless the project owner explicitly reprioritizes the work. The approved association-table design is retained for a later implementation stage; it is not represented as implemented merely because it is documented here.

## 9. Design boundaries and non-goals

Governed MQT Quality-Document Retrieval does not authorize:

- General-purpose RAG across all enterprise domains.
- Automatic document approval.
- AI-based acceptance-limit conflict resolution.
- AI-based measurement evaluation or disposition.
- Autonomous quality-hold release or batch release.
- Retrieval of unapproved, revoked, superseded, failed, or cross-tenant documents.
- Automatic granting of RAG permissions to AutoUser or human roles.
- Facility-level document authorization before document/facility ownership is defined.
- Silent mutation of approved document versions, chunk sets, or governance history.
- Database extension installation or schema migration without separate database readiness evidence and explicit approval.
- Treating successful chunk generation as proof that embeddings are complete.
- Approving or retrieving a chunk set whose embedding lifecycle is not EMBEDDED.

## 10. Acceptance criteria

Governed MQT Quality-Document Retrieval is acceptable when the implementation demonstrates all of the following:

### Embeddings and chunk processing
- Gemini is accessed only through the provider-neutral embedding contract.
- Model configuration is `gemini-embedding-2` with exactly 768 dimensions.
- Invalid, non-finite, incomplete, or wrong-dimension vectors are rejected.
- Chunk processing and embedding have separate, version-aware lifecycle states.
- Embedding uses claim-token/lease concurrency control; expired claims can be recovered and stale workers are rejected.
- All chunk vectors and embedding metadata are persisted atomically; failed or incomplete processing produces no searchable partial set.
- Embedding retries are safe and database persistence is idempotent.
- Exact source document/version/extraction eligibility is checked before chunking, embedding claim, vector persistence, and approval.
- Human approval requires both CHUNKED and EMBEDDED states.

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

## 11. Open verification gates

The following are remaining verification tasks, not permission to bypass approval controls:

1. **Database schema readiness — verified locally on 2026-12-05:** read-only results from both the application and test databases report PostgreSQL 18.7, pgvector 0.8.7, Alembic revision `f3a91c6d8e20`, `vector(768)` on `documents.document_chunks.embedding`, the embedding lifecycle columns, and the reviewed composite foreign keys. Both databases currently contain zero document chunks and zero embedded chunks. This is schema readiness, not evidence of ingestion, live embedding, retrieval, or deployment readiness.
2. **Permission provisioning — code updated, database not yet provisioned:** the central catalogue defines retrieve/approve/revoke permissions. The local bootstrap now creates all three permission records, grants retrieval only to `QUALITY_VIEWER`, and provisions a separate `QUALITY_DOCUMENT_GOVERNOR` role with approve/revoke role-permission links. It does not assign the governor role to a user. Database writes still require the bootstrap's explicit `CREATE` confirmation.
3. Add a dedicated provisioning test proving the intended role-permission graph and that no governor user assignment is created.
4. Add PostgreSQL-backed concurrency tests for competing embedding claims and concurrent governance decisions. Existing unit tests and row-locking code are not a substitute for this database-level evidence.
5. Demonstrate a live Gemini embedding call and a complete controlled MQT document lifecycle after an approved quality document is available.
6. Retrieval API, query embedding/answer orchestration, citation validation, abstention, prompt-injection defenses, and the sample-scoped Quality Team Agent API/UI are implemented on `feature/stage-9-rag-orchestration`. Authored backend/frontend test cases and local execution remain pending operator validation; live Gemini and populated-corpus end-to-end evaluation are still open.
7. Validate the production-order test-plan and COA requirements against the existing MQT entity inventory before proposing schema changes.

Do not claim the full RAG retrieval path or deployment readiness is complete until the applicable end-to-end gates pass.

## 12. Decision summary

Approved Governed MQT Quality-Document Retrieval direction:

- PostgreSQL + pgvector.
- Gemini embeddings through a provider-neutral adapter.
- `gemini-embedding-2`, exactly 768 dimensions.
- MQT quality-document-only initial scope.
- Explicit human approval and revocation for exact versioned chunk sets.
- Versioned, immutable chunk lifecycle and a separate claim/lease-controlled embedding lifecycle with no partial searchability.
- Human approval requires successful chunking and complete embedding; tenant-scoped authorization and approval-aware retrieval remain mandatory.
- Approved role policy: `QUALITY_VIEWER` receives retrieval only; `QUALITY_DOCUMENT_GOVERNOR` holds approve/revoke permissions and is not automatically assigned to a user; AutoUser and service principals receive no RAG permissions.
- Local schema readiness was confirmed in both databases on 2026-12-05 at Alembic revision `f3a91c6d8e20`, with pgvector 0.8.7 and `vector(768)`; both databases remain empty of document chunks and embeddings.
- The bootstrap code provisions the approved permission/role graph after explicit operator confirmation; the database has not yet been provisioned with these permission records or grants.
- No live Gemini API, populated RAG corpus, complete retrieval workflow, or deployment readiness is implied.
- Page/section provenance, prompt-injection defenses, and evidence-grounded answers.
- Deterministic MQT rules remain authoritative for specifications, test requirements, measurements, disposition, release, and COA.
- One product test definition per test; customer requirements do not duplicate tests; Quality may record multiple samples/executions; COA displays each test once under approved reporting rules.

This document records requirements and design decisions. Implementation status, test evidence, database migration state, and deployment readiness must be reported separately against the exact commit and environment verified.
