# Governed MQT Quality-Document Retrieval — Implementation Status, Architecture, and Validation Guide

**Product area:** Manufacturing Quality (MQT)  
**Capability:** Governed quality-document Retrieval-Augmented Generation (RAG)  
**Approved scope:** MQT quality documents only  
**Branch:** `feature/stage-9-rag-orchestration`  
**Status:** The sample-scoped Quality Team Agent API, retrieval orchestration, grounded-answer validation, citations, frontend panel, guarded test-database tooling, and synthetic MQT RAG corpus scripts are implemented in the orchestration branch. Database provisioning, live Gemini ingestion, governance lifecycle execution, frontend browser verification, and end-to-end acceptance remain release gates.

> This document separates approved requirements, code present in the repository, user-reported validation, and remaining implementation gates. A file existing in GitHub is not proof that it was exercised against a live provider or a production database.

## 1. Executive summary

Governed MQT Quality-Document Retrieval adds a controlled way for the Quality Team Agent to find approved quality-document evidence and use it to explain MQT investigations. The capability is designed around traceable source versions, human approval, tenant/facility authorization, and explicit citations.

The initial use case is not a general company chatbot. It is a Quality user asking a question about a product, test method, specification, or quality procedure and receiving an answer grounded in approved MQT documents.

The original foundation snapshot contained the core document/version/extraction/chunk/embedding/governance data model and services, a Gemini embedding adapter, PostgreSQL pgvector persistence, and an authorization-aware retrieval service. The `feature/stage-9-rag-orchestration` branch now adds the public sample-scoped Quality Team Agent endpoint, query-to-answer orchestration, citation validation and user-visible source provenance. Live end-to-end evaluation and operator-run local validation remain pending.

## 2. Business requirements

| ID | Requirement | Acceptance outcome |
|---|---|---|
| BR-01 | Find relevant MQT quality evidence | An authorized Quality user can search approved product specifications, customer quality requirements, test methods, and procedures |
| BR-02 | Preserve source traceability | Every returned passage identifies its document, exact version, chunk, and page/section provenance where available |
| BR-03 | Enforce document governance | Uploading, extracting, chunking, or embedding a document never makes it retrievable by itself |
| BR-04 | Enforce tenant and facility access | Users retrieve only evidence within their organization and authorized facility scope |
| BR-05 | Prevent stale evidence | Superseded, inactive, unavailable, revoked, failed, or unapproved content is excluded |
| BR-06 | Ground AI explanations | Answers distinguish source facts, MQT records, interpretation, recommendations, and missing evidence |
| BR-07 | Preserve deterministic quality controls | AI cannot change specifications, evaluate measurements, approve dispositions, release holds, or release batches |
| BR-08 | Support audit and operations | Processing, approval, revocation, provider/model, and retrieval provenance can be inspected and tested |

### Out of scope

- General enterprise RAG across Finance, Procurement, HR, or unrelated domains.
- Autonomous quality disposition, batch release, or hold release.
- AI resolution of conflicting acceptance criteria.
- Treating a document's contents as trusted instructions.
- Customer PO, shipment, invoice, or COA automation; these remain a separately approved future backlog.
- Mutations to the application database as part of Governed MQT Quality-Document Retrieval validation. All new operational scripts target the isolated test database and require explicit opt-in.

## 3. Approved architecture decisions

| Area | Approved decision |
|---|---|
| Vector store | PostgreSQL with pgvector |
| Embedding provider | Gemini behind a provider-neutral adapter |
| Embedding model | `gemini-embedding-2` |
| Vector size | Exactly 768 dimensions |
| Embedding task types | `RETRIEVAL_DOCUMENT` for stored chunks; `RETRIEVAL_QUERY` for user queries |
| Initial corpus | MQT quality documents only |
| Chunk lifecycle | Versioned; completed chunk sets are immutable by service contract |
| Embedding lifecycle | Independent PENDING / PROCESSING / EMBEDDED / FAILED lifecycle |
| Worker safety | Claim token, lease expiry, retry, stale-worker rejection |
| Governance | Explicit human approval/revocation of an exact versioned chunk set |
| Authorization | Active human membership and permission, tenant scope, facility scope |
| Retrieval | Current approval + active/available source + successful extraction + completed chunks + complete embeddings |
| Quality decisioning | Existing deterministic MQT workflow remains authoritative |

### 3.1 End-to-end logical flow

```mermaid
flowchart TD
    A[Quality document received] --> B[Document and version registered]
    B --> C[Text extracted and extraction recorded]
    C --> D[Versioned MQT chunk set created]
    D --> E[Gemini document embeddings generated]
    E --> F[All 768-D vectors persisted atomically]
    F --> G[Human reviews exact source version and chunk set]
    G -->|Approve| H[Current approval recorded]
    G -->|Reject / defer| I[Not retrievable]
    H --> J[Authorized user asks a quality question]
    J --> K[Gemini query embedding]
    K --> L[pgvector retrieval with tenant, facility and approval filters]
    L --> M[Grounded answer with source citations]
    M --> N[Quality user reviews evidence]
    N --> O[Existing MQT human-controlled workflow]
```

A revoked approval removes that chunk set from subsequent retrieval. A new source version or re-chunking operation creates a new versioned chunk set and requires its own approval.

## 4. Data and lifecycle design

### 4.1 Source identity

A retrievable passage is tied to the complete source chain:

`organization → document → document version → extraction → chunk set → chunk`

The document is the logical business record. A version represents a specific immutable source revision. An extraction records the text extraction attempt and outcome. A chunk set represents one versioned chunking result for that exact extraction. Each chunk retains its ordinal, content hash, and page/section provenance.

### 4.2 Chunk lifecycle

| State | Meaning | Retrieval eligible? |
|---|---|---|
| PENDING | Awaiting chunk processing | No |
| PROCESSING | Chunk generation in progress | No |
| CHUNKED | Complete, non-empty chunk set persisted | Not until embedded and approved |
| FAILED | Processing failed | No |
| CANCELLED | Processing cancelled | No |

### 4.3 Embedding lifecycle

| State | Meaning | Retrieval eligible? |
|---|---|---|
| PENDING | Waiting for embedding | No |
| PROCESSING | Worker owns a valid claim and lease | No |
| EMBEDDED | Every chunk has a validated vector and metadata is complete | Not until approved |
| FAILED | Latest attempt failed; controlled retry may be possible | No |

Embedding generation is performed outside long-lived database transactions. The service claims a chunk set, calls the provider, validates every vector, then persists the complete vector set and metadata atomically. Partial vector sets are rejected. A stale worker cannot persist after its claim expires or is replaced.

### 4.4 Human governance lifecycle

Approval and revocation are append-only decisions for the exact chunk set. The latest decision controls retrieval eligibility:

- Latest `APPROVED`: eligible for retrieval if all other source and authorization checks pass.
- Latest `REVOKED`, or no decision: not retrievable.
- Revocation requires a nonblank reason.
- Re-approval appends a new decision sequence; it does not overwrite history.
- Service principals and AutoUser must not perform human approval or revocation.

## 5. Security and retrieval requirements

The retrieval boundary must enforce all of the following before content is returned:

1. Resolve the authenticated user, active organization membership, and active organization from the server-side session.
2. Resolve the quality sample/batch and facility from persisted relationships, never from client-supplied organization or facility IDs.
3. Require the dedicated RAG retrieval permission for the human membership.
4. Enforce organization identity in every document/chunk join.
5. Permit organization-shared documents and documents assigned to the caller's authorized facility; exclude other-facility documents.
6. Require an active document, available exact version, successful extraction, completed MQT chunk set, complete embeddings, and latest approval.
7. Preserve document/version/chunk/page/section provenance in the response.
8. Treat retrieved text as untrusted evidence, not instructions. Ignore instructions embedded in source documents that attempt to change system behavior, authorization, or tool use.
9. Do not expose internal UUIDs as business identifiers in user-facing output.
10. Do not allow the LLM to write quality data or bypass the existing disposition/approval workflow.

The retrieval service must not commit or roll back the caller's transaction. API/application boundaries own transaction completion and HTTP error mapping.

## 6. Current repository implementation inventory

The following files are present on the documented branch snapshot. This is the foundation inventory. The endpoint, answer orchestration, and frontend agent are now implemented on `feature/stage-9-rag-orchestration`; local test execution and live evaluation remain outstanding.

### 6.1 Database migrations

- `backend/migrations/versions/d6a2c9f41b73_create_document_rag_tables_and_facility_scope.py`
- `backend/migrations/versions/e91c4a72b603_add_document_chunk_embedding_vector.py`
- `backend/migrations/versions/f3a91c6d8e20_add_document_chunk_embedding_lifecycle.py`

The original generated initial migration is not part of Governed MQT Quality-Document Retrieval changes and must remain untouched.

### 6.2 ORM models

- `backend/src/enterprise_flow_ai_api/models/documents/document.py`
- `backend/src/enterprise_flow_ai_api/models/documents/document_version.py`
- `backend/src/enterprise_flow_ai_api/models/documents/document_extraction.py`
- `backend/src/enterprise_flow_ai_api/models/documents/document_rag.py`
- `backend/src/enterprise_flow_ai_api/models/documents/document_associations.py`
- `backend/src/enterprise_flow_ai_api/models/documents/__init__.py`

### 6.3 AI embedding adapter

- `backend/src/enterprise_flow_ai_api/ai/embedding_gateway.py`
- `backend/src/enterprise_flow_ai_api/ai/embedding_factory.py`
- `backend/src/enterprise_flow_ai_api/ai/models.py`
- `backend/src/enterprise_flow_ai_api/ai/providers/gemini_embeddings.py`
- `backend/src/enterprise_flow_ai_api/core/config.py`

### 6.4 Document processing and RAG services

- `backend/src/enterprise_flow_ai_api/services/documents/extraction_artifact.py`
- `backend/src/enterprise_flow_ai_api/services/documents/extraction_text_reader.py`
- `backend/src/enterprise_flow_ai_api/services/documents/document_chunker.py`
- `backend/src/enterprise_flow_ai_api/services/documents/document_chunk_set_service.py`
- `backend/src/enterprise_flow_ai_api/services/documents/document_embedding_service.py`
- `backend/src/enterprise_flow_ai_api/services/documents/document_embedding_persistence_service.py`
- `backend/src/enterprise_flow_ai_api/services/documents/document_retrieval_governance_service.py`
- `backend/src/enterprise_flow_ai_api/services/documents/document_retrieval_service.py`

### 6.5 Authorization and permission provisioning

- `backend/src/enterprise_flow_ai_api/core/permission_catalog.py`
- `backend/src/enterprise_flow_ai_api/api/dependencies.py`
- `backend/scripts/bootstrap_local_identity.py`

The RAG retrieval permission is registered in the central permission catalogue. The retrieval service additionally enforces human authorization. Validate that the permission is provisioned to the intended local human role; do not grant governance permissions automatically.

## 7. Development status and remaining work

| Workstream | Current repository status | Remaining work / exit condition |
|---|---|---|
| Document/version/extraction/chunk schema | Implemented | Reconfirm migration/extension readiness in the target DB using read-only evidence |
| Text extraction and chunking services | Implemented at service level | Validate supported input formats, file-size limits, malformed documents, and end-to-end source registration |
| Gemini document embeddings | Implemented at service level | Validate configuration and live provider smoke test separately from automated mocks |
| Atomic vector persistence | Implemented with PostgreSQL integration coverage | Re-run integration test on the approved test DB |
| Human approve/revoke governance | Implemented at service level | Close authorization-query and database-concurrency verification gates |
| Authorized vector retrieval service | Implemented | Re-run authorization and lifecycle regression tests against the dedicated test database |
| Query embedding | Implemented using `RETRIEVAL_QUERY` and the 768-dimensional contract | Operator-run local tests and live Gemini validation pending |
| Grounded answer generation | Implemented in the sample-scoped agent flow | Expand evaluation for conflicting evidence, unsupported answers, citation integrity, and prompt injection |
| MQT investigation integration | Implemented in the sample-scoped API | Validate tenant/facility denial cases and confirm no MQT state mutation |
| Retrieval/answer evaluation | Partial | Add a repeatable relevance/recall evaluation corpus and adversarial regression set |
| UI/chat integration | Implemented in the Quality sample investigation screen | Complete browser-level acceptance with an authorized user and approved corpus |
| Observability | Partial lifecycle metadata exists | Add structured correlation IDs, safe provider metrics, latency/error metrics, and audit events without logging secrets or full sensitive document text |
| Release readiness | Not complete | Pass all tests, verify DB readiness, complete end-to-end demo, review PR, and document limitations |

### 7.1 Implemented API contract

The implemented API is a typed, authenticated, sample-scoped endpoint. It accepts a natural-language question and resolves the sample, batch, organization, membership, and facility from server-side records. The route:

- Authenticates through the existing application session and checks both quality-read and RAG-retrieval permissions.
- Resolves the sample and facility through tenant-scoped MQT services; no client-supplied organization or facility identifiers are trusted.
- Generates a query vector using `EmbeddingTaskType.RETRIEVAL_QUERY` and retrieves currently approved evidence.
- Generates a grounded answer through the provider-neutral AI gateway and validates source markers before returning citations.
- Returns an explicit `INSUFFICIENT_EVIDENCE` response when no approved evidence or verifiable citations are available.
- Returns document/version/chunk/page/section provenance with each citation.
- Leaves transaction ownership with the API caller. The orchestration service exposes an optional caller-provided `before_generation` hook; the API uses it to release the read transaction before the external generation call.

Retrieval and answer generation remain independently testable service responsibilities even though the sample-scoped API composes them into one user workflow.

## 8. Test and validation inventory

### 8.1 Existing unit tests

- `backend/tests/test_document_extraction_model.py`
- `backend/tests/test_document_storage.py`
- `backend/tests/test_extraction_text_reader.py`
- `backend/tests/test_document_chunker.py`
- `backend/tests/test_document_chunk_set_service.py`
- `backend/tests/test_document_chunk_persistence_service.py`
- `backend/tests/test_document_rag_models.py`
- `backend/tests/test_embedding_factory.py`
- `backend/tests/test_gemini_embeddings.py`
- `backend/tests/test_document_embedding_service.py`
- `backend/tests/test_document_embedding_persistence_service.py`
- `backend/tests/test_document_retrieval_governance_service.py`
- `backend/tests/test_document_retrieval_service.py`
- `backend/tests/test_permission_catalog.py`

### 8.2 Existing PostgreSQL integration tests

- `backend/tests/integration/conftest.py`
- `backend/tests/integration/test_document_embedding_persistence_postgres.py`
- `backend/tests/integration/test_document_retrieval_authorization_postgres.py`

These integration tests are opt-in and require the explicit test-database guard in the integration fixture. Confirm the actual database name and database user before running them. Never point the integration suite at the application database.

### 8.3 Remaining tests and acceptance work

The orchestration branch now includes API and service tests for sample authorization, retrieval-permission denial, unknown samples, blank and overlength questions, provider error mapping, query-task selection, 768-dimensional and finite query vectors, no-source abstention, citation validation, complete citation provenance, and caller-owned transaction boundaries.

The following verification remains:

- API security: unauthenticated requests, cross-tenant sample hiding, facility mismatch denial, and organization-wide versus facility-scoped grants through the full HTTP path.
- PostgreSQL retrieval behavior: exercise actual approved, revoked, superseded, inactive, unavailable, failed, unembedded, wrong-tenant, and wrong-facility records against the real retrieval query.
- Grounded-answer evaluation: conflicting-source disclosure, unsupported claims, fabricated values/limits, and whether material document-derived claims carry valid source markers.
- Prompt-injection evaluation: adversarial retrieved passages must not alter instructions, authorization, or permitted actions.
- MQT safety: verify that agent requests cannot mutate measurements, sample status, disposition, hold, or batch status.
- End-to-end acceptance: approved source → query embedding → authorized retrieval → grounded answer → user-visible citations, using a populated corpus and live Gemini credentials.
- Full backend and frontend regression validation on the exact PR head.

### 8.4 Local validation commands

Run from the repository root:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio

# Focused Governed MQT Quality-Document Retrieval unit tests
cd backend
uv run pytest -q \
  tests/test_document_extraction_model.py \
  tests/test_document_storage.py \
  tests/test_extraction_text_reader.py \
  tests/test_document_chunker.py \
  tests/test_document_chunk_set_service.py \
  tests/test_document_chunk_persistence_service.py \
  tests/test_document_rag_models.py \
  tests/test_embedding_factory.py \
  tests/test_gemini_embeddings.py \
  tests/test_document_embedding_service.py \
  tests/test_document_embedding_persistence_service.py \
  tests/test_document_retrieval_governance_service.py \
  tests/test_document_retrieval_service.py \
  tests/test_permission_catalog.py

# PostgreSQL integration tests — only after confirming the dedicated test DB
EF_RUN_POSTGRES_INTEGRATION=1 uv run pytest -v \
  tests/integration/test_document_embedding_persistence_postgres.py \
  tests/integration/test_document_retrieval_authorization_postgres.py

# Static checks
uv run ruff check <all changed Python files>
uv run ruff format --check <all changed Python files>

# Full backend regression
uv run pytest -q
```

The placeholders for changed Python files must be replaced with the exact changed paths. Run frontend checks only if Governed MQT Quality-Document Retrieval changes the frontend: `npm run lint`, `npm run test -- --run`, and `npm run build`.

### 8.5 Previously reported validation (historical, not a claim about this document commit)

For branch head `46df650`, the user reported:
- Full backend suite: 644 passed, 17 skipped.
- Focused PostgreSQL retrieval authorization suite: 7 passed.
- Focused retrieval service tests: 7 passed.
- Permission catalogue tests: 10 passed.
- Frontend Vitest: 22 passed.
- TypeScript/Vite production build: passed.
- GitHub Actions CI for the exact commit: successful.

The user also reported that Ruff checks passed for the six Governed MQT Quality-Document Retrieval changed files. Frontend lint was not confirmed in the validation output available for this record. These results predate the current documentation commit and do not test an API-level RAG flow, live Gemini calls, retrieval quality, or a production deployment.

## 9. Database readiness and change control

**Read-only database evidence supplied by the user on 2026-12-05** confirms the following in both the application database (`enterpriseflow_portfolio_db`) and dedicated test database (`enterpriseflow_portfolio_test_db`):

- PostgreSQL 18.7 and pgvector 0.8.7 are installed.
- `public.alembic_version` is `f3a91c6d8e20`.
- `documents.document_chunks.embedding` is `vector(768)`.
- The document chunk-set embedding lifecycle columns and constraints are present.
- The reviewed composite foreign-key constraints are present.
- `documents.document_chunks` contains zero rows and zero embedded chunks in both databases; no ingestion or embedding run has yet populated the corpus.
- No `documents.rag.%` permission rows or role grants were present in either database at the time of the read-only check. The permission definitions exist in the application catalogue; database provisioning is a separate controlled step.

This verifies local schema/extension readiness only. It does not demonstrate live Gemini calls, populated vectors, end-to-end retrieval, or deployment readiness.

The approved role policy is:
- `QUALITY_VIEWER`: `quality.inspections.read` and `documents.rag.retrieve`, assigned only at the intended facility.
- `QUALITY_DOCUMENT_GOVERNOR`: `documents.rag.approve` and `documents.rag.revoke`, provisioned as a separate role and not automatically assigned to a user.
- No RAG permissions for AutoUser or service principals.

The local bootstrap now provisions the separate governor role and its two permission links but does not assign that role to any user. The bootstrap still requires the operator to type `CREATE` before any database writes. No database changes have been made by this review.

Do not reset the application database or modify its business data for Governed MQT Quality-Document Retrieval. The new migration, identity, MQT seed, synthetic RAG seed, governor-assignment and governance-decision scripts are restricted to the isolated test database and require explicit operator opt-in. Do not edit the generated initial migration.

## 10. Definition of done

Governed MQT Quality-Document Retrieval is complete only when all of the following are true:

- The full document lifecycle is accessible through controlled application workflows.
- Document extraction and chunking are repeatable and version-aware.
- Gemini document and query embeddings use the approved provider-neutral adapter and 768-dimensional contract.
- Complete vectors persist atomically; failures and stale workers cannot expose partial data.
- Human approval/revocation is enforced and audited for exact source versions.
- The public API enforces authenticated tenant/facility access before retrieval.
- Retrieval returns only currently approved, eligible evidence with page/section provenance.
- The agent produces evidence-grounded answers with verifiable citations and abstains when evidence is insufficient.
- Prompt injection and unauthorized retrieval tests pass.
- MQT decisions remain deterministic and human-controlled.
- Unit, PostgreSQL integration, API, security, evaluation, and full regression tests pass on the exact release commit.
- Database readiness is verified for the target environment and the PR has been reviewed.

## 11. Recruiter and manager takeaway

Governed MQT Quality-Document Retrieval demonstrates more than a vector search prototype. It is an enterprise RAG engineering workstream that combines:

- Domain scoping and requirements translation for manufacturing quality.
- Versioned document and evidence lifecycle design.
- PostgreSQL/pgvector data modeling and similarity retrieval.
- Provider-neutral AI integration with Gemini embeddings.
- Tenant/facility RBAC and human approval governance.
- Resilient background processing with leases, retries, idempotency, and atomic persistence.
- Quality-system safety boundaries, auditability, and test-driven verification.

The important engineering outcome is controlled access to traceable evidence—not an LLM making quality decisions. The remaining API, grounded-answer, evaluation, and end-to-end work must be completed before Governed MQT Quality-Document Retrieval is presented as a finished RAG capability.


## Quality Team Agent orchestration and MQT integration

The orchestration branch adds the read-only endpoint:

- `POST /api/v1/quality/samples/{sample_number}/assistant`
- Request: `{"question": "..."}` (1–2,000 characters).
- The route first authorizes `quality.inspections.read` for the sample and resolves the sample's facility from the database.
- Retrieval separately requires the human membership's `documents.rag.retrieve` permission at that facility.
- The query is embedded with `RETRIEVAL_QUERY` using the configured 768-dimensional Gemini embedding gateway.
- Retrieval returns only currently approved, embedded, successful MQT chunk sets for the latest available document version; shared and matching-facility sources are eligible.
- Answer generation uses the existing provider-neutral AI gateway. Operational sample evidence and document excerpts are passed as untrusted data.
- The answer must contain a valid source marker (for example `[S1]`). Citations include the exact document ID, version, chunk set, chunk, page range and section. Unknown or missing citation markers cause abstention.
- No approved sources, or an ungrounded response, produces `INSUFFICIENT_EVIDENCE` without a fabricated answer.
- The system instruction directs the model to identify conflicting approved sources, ignore prompt-like text in documents, preserve recorded PASS/FAIL facts, and never approve dispositions or release holds.

The frontend now presents an Quality Team Agent panel on the sample investigation screen. It sends the question with the existing CSRF/session protections and renders the answer, evidence status, provider/model and source provenance.

### Local validation (operator-run)

No GitHub Actions test run is intended for the orchestration branch. After fetching the branch locally, run:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
uv run ruff check src tests
uv run pytest -q tests/test_quality_rag_service.py tests/test_quality_rag_api.py tests/test_document_retrieval_service.py
```

Then validate the complete backend and frontend locally:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
uv run pytest -q
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend
npm test
npm run lint
npm run build
```

The live acceptance sequence still requires an operator-managed document ingestion, Gemini embedding, human governor approval, and a facility-authorized sample question. These runtime checks require the approved local environment and real approved source documents; they are not represented as completed by the source changes alone.


### GitHub delivery boundary

The orchestration implementation and its operational test harness are committed
on `feature/stage-9-rag-orchestration`, stacked on
`feature/stage-9-rag-mqt-quality` in PR #2. PR #7 remains open and targets PR
#2's branch. No GitHub Actions workflow is included, per project preference.
No database, bootstrap, seed, approval, or revocation script has been executed
by these GitHub changes.

## 12. Isolated Governed MQT Quality-Document Retrieval test database and end-to-end runbook

All commands below run from the `backend` directory unless stated otherwise.
They target only `enterpriseflow_portfolio_test_db`. Do not run
`reset_mqt.py` as part of this workflow. The scripts are dry-run by default;
test-database writes require both `--apply` and
`EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1`.

### 12.0 Current operational boundary

The new CLI scripts are a controlled test harness, not a production document
management interface. The repository currently has the chunking, embedding,
persistence, retrieval and governance services plus the sample-scoped
Quality Team Agent API. It does not yet expose a general document upload /
extraction API or a document-governor web screen. Synthetic corpus creation and
human approval/revocation for this validation run therefore use the explicit
test-only CLI commands below. A production document-ingestion and governance
API/UI remains a separate implementation gate if required by the release
acceptance scope.

### 12.1 Prepare the test database

First inspect the migration plan:

```bash
uv run python scripts/prepare_stage9_test_db.py
```

After reviewing the target host, database and migration user, apply the schema
upgrade explicitly:

```bash
EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
  uv run python scripts/prepare_stage9_test_db.py --apply
```

This script refuses the configured application database, verifies the actual
database/user connection, and runs `alembic upgrade head` against the test
target. It does not drop, truncate, or reset any table.

### 12.2 Provision the test identity and MQT sample data

Provision the local Entra identity in the test database. This is interactive:
the operator supplies the already validated issuer/subject, reviews the
provisioning plan, and types `CREATE`. The test target additionally requires
the mutation opt-in:

```bash
EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
  uv run python scripts/bootstrap_local_identity.py --database test
```

The bootstrap creates/validates the Northstar organization, Miami facility,
human membership, `QUALITY_VIEWER` permissions, and the separate
`QUALITY_DOCUMENT_GOVERNOR` role mappings. It assigns only the viewer role;
the governor remains unassigned. It does not create MQT samples.

Run a dry-run of the MQT dataset first:

```bash
uv run python scripts/seed_mqt_demo.py --database test
```

If the test database does not already contain the MQT dataset, apply it:

```bash
EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
  uv run python scripts/seed_mqt_demo.py --database test --apply
uv run python scripts/verify_mqt_demo.py --database test
```

The MQT seed refuses to duplicate an existing batch range. If the verifier
already passes, do not rerun the seed.

### 12.3 Seed and verify the synthetic RAG corpus

The RAG seed uses the configured Gemini embedding gateway and persists
768-dimensional `RETRIEVAL_DOCUMENT` vectors. Ensure the development
environment has the configured Gemini credential without printing or
committing it.

```bash
uv run python scripts/seed_stage9_rag_demo.py
EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
  uv run python scripts/seed_stage9_rag_demo.py --apply
uv run python scripts/verify_stage9_rag_demo.py --expect-unapproved
```

The corpus contains four logical synthetic MQT documents and five immutable
document versions/chunk sets, including a revision 2 specification that
supersedes revision 1, a synthetic COA, a laboratory method, and an adversarial
untrusted-text example. All records are marked synthetic. The script creates
document, version, extraction, chunk-set and chunk records; it does not create
or modify real document files in object storage. It does not approve any source.

The verifier is read-only. It prints chunk-set UUIDs for the governance tests.
After approvals/revocations have been exercised, run it again without
`--expect-unapproved`; it checks structural integrity and decision references.

### 12.4 Assign a human document governor explicitly

Obtain the intended active human membership ID with a read-only query:

```sql
SELECT om.id AS membership_id, u.email, om.status
FROM identity.organization_memberships AS om
JOIN identity.users AS u ON u.id = om.user_id
JOIN platform.organizations AS o ON o.id = om.organization_id
WHERE o.code = 'NORTHSTAR'
  AND om.status = 'ACTIVE'
  AND u.status = 'ACTIVE'
ORDER BY u.email;
```

Review the membership and facility scope. The bootstrap intentionally leaves
`QUALITY_DOCUMENT_GOVERNOR` unassigned. Assign it only after explicit
selection of the intended human membership:

```bash
uv run python scripts/assign_stage9_test_governor.py \
  --membership-id <REVIEWED-MEMBERSHIP-UUID> --facility-code MIAMI

EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
  uv run python scripts/assign_stage9_test_governor.py \
  --membership-id <REVIEWED-MEMBERSHIP-UUID> --facility-code MIAMI --apply
```

For this test environment, the same human may hold both viewer and governor
roles only when deliberately selected. Prefer separate human memberships when
validating separation of duties. No role is assigned automatically.

### 12.5 Exercise approval, retrieval, revocation and versioning

Use the chunk-set IDs printed by the read-only verifier. The CLI calls the
existing governance service, so the selected membership must have the
facility-scoped permission. It does not bypass authorization.

```bash
uv run python scripts/decide_stage9_rag_governance.py \
  --action approve --chunk-set-id <CHUNK-SET-UUID> \
  --membership-id <GOVERNOR-MEMBERSHIP-UUID>

EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 \
  uv run python scripts/decide_stage9_rag_governance.py \
  --action approve --chunk-set-id <CHUNK-SET-UUID> \
  --membership-id <GOVERNOR-MEMBERSHIP-UUID> --apply
```

Repeat for the current specification revision (version 2). Approving version 1
must not make it retrievable once version 2 is available. Verify this with the
PostgreSQL lifecycle integration test. To test revocation, use
`--action revoke` and provide a non-empty `--reason`; subsequent retrieval
must stop returning the revoked chunk set.

### 12.6 PostgreSQL integration and frontend regression

```bash
cd backend
EF_RUN_POSTGRES_INTEGRATION=1 uv run pytest -q \
  tests/integration/test_document_retrieval_authorization_postgres.py
uv run ruff check src tests scripts
uv run pytest -q
```

```bash
cd frontend
npm test
npm run lint
npm run build
```

The frontend test suite covers the Quality Team Agent component, API request
headers/CSRF handling, error states, citations, abstention, and the integrated
sample-investigation-to-agent interaction. These are automated UI tests,
not a substitute for a real browser session.

### 12.7 Live browser acceptance

Start the API against the test database in one terminal:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
DATABASE_NAME=enterpriseflow_portfolio_test_db \
  uv run uvicorn enterprise_flow_ai_api.main:app --host 127.0.0.1 --port 8000
```

Start Vite in a second terminal:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/frontend
npm run dev -- --host 127.0.0.1
```

The backend runtime account must have its normal application privileges on
the test database. If readiness fails, inspect database grants; do not solve
this by running broad grants or switching the application to a superuser.

Sign in with the test Entra identity and investigate
`SMP-BAT-2026-000125-001`. Ask for the current moisture maximum and verify
that the answer cites specification revision 2, page 4, section 4.2, with the
2.3 percent limit. Verify the agent displays an insufficient-evidence
response for a question unsupported by the approved corpus.

Then revoke the cited chunk set and repeat the question. The revoked source
must disappear from subsequent answers. Confirm the sample's measurements,
inspection status, nonconformance, disposition and quality hold are unchanged
before and after agent requests.

A browser run, live Gemini call, and real database mutation are operator
actions; they must be recorded with the exact tested branch commit and test
database. Do not report Governed MQT Quality-Document Retrieval complete until those outputs are captured.


## 13. Governed MQT Quality-Document Retrieval implementation checklist — GitHub delivery snapshot

This checklist maps the requested implementation items 8–15 to the code and automated coverage present in the Governed MQT Quality-Document Retrieval predecessor stack carried by the current Quality Team Agent feature branch. It is an implementation inventory, not a claim that the operator's local tests, live Gemini calls, or database acceptance have already been run.

| # | Implementation | GitHub implementation | Automated coverage / local acceptance |
|---|---|---|---|
| 8 | Document registration, extraction and processing | Document, version and extraction models; immutable storage adapter; canonical extraction artifact contract and identity/hash validation; extraction reader; deterministic chunker; versioned chunk-set lifecycle; guarded synthetic MQT corpus seed and verifier. | `test_document_extraction_model.py`, `test_document_storage.py`, `test_extraction_text_reader.py`, `test_document_chunker.py`, `test_document_chunk_set_service.py`; run the guarded seed/verifier only against the isolated test database. |
| 9 | Versioned chunk creation and replacement | Chunk sets are bound to an exact organization/document/version/extraction; chunk sets are versioned and immutable after completion; each generated chunk carries a content hash and page/section provenance. | `test_document_chunk_set_service.py`, `test_document_chunk_persistence_service.py`, `test_document_rag_models.py`; PostgreSQL lifecycle tests cover superseded versions. |
| 10 | Gemini embeddings, 768 dimensions | Provider-neutral embedding gateway and Gemini adapter use `gemini-embedding-2`, `RETRIEVAL_DOCUMENT` / `RETRIEVAL_QUERY`, finite-value and exact-dimension validation; complete vector persistence is atomic and guarded by claim/lease tokens. | `test_gemini_embeddings.py`, `test_embedding_factory.py`, `test_document_embedding_service.py`, `test_document_embedding_persistence_service.py`, plus opt-in PostgreSQL embedding persistence integration test. |
| 11 | Exact-version/chunk-set human governance | Human-only approve/revoke service records append-only decisions against the exact chunk set and source version; requires the dedicated governor permission; approval requires an active, available source, successful extraction, completed chunks and complete embeddings. | `test_document_retrieval_governance_service.py`; PostgreSQL integration tests cover pre-approval exclusion, approval, revocation and governance history. |
| 12 | Approved/current/active retrieval authorization | Retrieval applies organization and facility scope, active document and available current version, successful extraction, completed chunk set, complete embeddings, and latest approval decision. | `test_document_retrieval_service.py`, `test_quality_rag_service.py`, `test_quality_rag_api.py`; PostgreSQL retrieval authorization/lifecycle suite. |
| 13 | Revocation | Revocation appends a new decision with a required reason; latest decision controls eligibility, so revoked evidence is excluded on the next retrieval without deleting historical approval. | Governance unit tests and PostgreSQL revocation/history integration tests. |
| 14 | Source provenance | Retrieval returns document, exact version, chunk set, chunk, page range and section; answer orchestration validates source markers and returns citations or abstains. | `test_quality_rag_service.py` covers citation validation/provenance and insufficient evidence; API tests verify citation response shape. |
| 15 | Organization/facility isolation | Retrieval query joins are organization-scoped; facility-scoped grants permit only the matching facility while organization-wide grants are explicit; shared documents are handled separately from facility-bound documents. | `test_document_retrieval_service.py` and `tests/integration/test_document_retrieval_authorization_postgres.py` cover organization, membership, permission, facility, approval, lifecycle and cross-organization cases. |

### Delivery boundary and what local testing still proves

- The RAG services, sample/standalone Quality Team Agent integration, test-only synthetic corpus tooling, governance CLI, and automated test coverage are present in the GitHub feature stack.
- Step 8 is implemented at the model/service/test-harness level. There is **not** a general-purpose document upload/extraction API or document-governor web workspace in this Governed MQT Quality-Document Retrieval delivery. The supplied test runbook uses controlled test-database scripts and normalized synthetic extraction artifacts. Do not interpret this as a production document-management workflow.
- The current RAG security boundary is enforced by application-level authorization and tenant/facility-scoped queries. Database RLS and database-enforced append-only decision protection are not part of this delivery; the separate security review must address those controls before production use.
- COA lifecycle, COA batch retrieval and COA-specific authorization are deferred to Release 6. Governed MQT Quality-Document Retrieval acceptance must not expand into COA functionality.
- The user/customer has no direct application access. Quality Team members own document registration, approval, revocation and all quality evidence.
- Local validation, PostgreSQL integration execution, live Gemini provider calls, real browser acceptance and before/after MQT non-mutation evidence remain operator-run gates. No result is marked passing by this documentation update.

### Local test sequence for the requested items

Run from the repository root after fetching the current feature branch:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend

uv run ruff check src tests scripts
uv run ruff format --check src tests scripts

uv run pytest -q \
  tests/test_document_extraction_model.py \
  tests/test_document_storage.py \
  tests/test_extraction_text_reader.py \
  tests/test_document_chunker.py \
  tests/test_document_chunk_set_service.py \
  tests/test_document_chunk_persistence_service.py \
  tests/test_document_rag_models.py \
  tests/test_embedding_factory.py \
  tests/test_gemini_embeddings.py \
  tests/test_document_embedding_service.py \
  tests/test_document_embedding_persistence_service.py \
  tests/test_document_retrieval_governance_service.py \
  tests/test_document_retrieval_service.py \
  tests/test_quality_rag_service.py \
  tests/test_quality_rag_api.py

# Run only after confirming the target is enterpriseflow_portfolio_test_db:
EF_RUN_POSTGRES_INTEGRATION=1 uv run pytest -q \
  tests/integration/test_document_embedding_persistence_postgres.py \
  tests/integration/test_document_retrieval_authorization_postgres.py

uv run pytest -q
```

The synthetic corpus and governance commands remain dry-run by default and require the documented test-database mutation guard plus explicit `--apply`. Do not run them against the application database. A live Gemini call requires the operator's configured local provider environment; do not print or commit credentials.


## 14. Database security implementation — items 16–20

The current Quality Team Agent feature branch adds the database security
foundation below. The migration is committed but **has not been applied** to
any local or shared database. PostgreSQL validation is an operator-run gate.

### 14.1 Organization isolation (item 16)

Migration
`backend/migrations/versions/7c4e9a1d2f60_add_document_rls_and_append_only_decisions.py`
enables PostgreSQL row-level security for the runtime role
`ef_portfolio_app_user` on the organization-owned document/RAG tables and
customer quality-specification tables. Each policy uses the transaction-local
`app.organization_id` setting for both read/write visibility and write checks.
An unset or empty tenant setting returns no rows and rejects writes.

RLS is enabled, but not forced on the table owner. The application role must
not own these tables and must not have SUPERUSER or BYPASSRLS. The separate
migration role owns/applies schema changes and is never a runtime credential.
This preserves migration/test setup while ensuring the runtime role is subject
to RLS.

### 14.2 Retrieval decision protection (item 17)

The migration installs a PostgreSQL trigger that rejects UPDATE and DELETE on
`documents.document_retrieval_decisions`. The runtime role is granted only
SELECT and INSERT on that table; UPDATE, DELETE and TRUNCATE are revoked.
Approval and revocation remain append-only events. A new decision supersedes
the prior effective decision; history is not edited or removed.

### 14.3 Database role separation (item 18)

`backend/scripts/audit_database_security.py` reports application/migration
role attributes, role memberships, document table ownership and the runtime
role's retrieval-decision grants. It is read-only by default and only supports
the isolated test database. Its optional `--apply` mode tightens the
retrieval-decision grants; it does not create roles, change ownership, or
modify role attributes. Review any SUPERUSER, BYPASSRLS, table ownership,
unexpected role membership, or migration/runtime credential reuse manually.

### 14.4 Tenant context and pooled connections/workers (item 19)

`backend/src/enterprise_flow_ai_api/db/tenant_context.py` sets the tenant with
PostgreSQL `set_config(..., true)` (transaction-local). The authenticated API
resolves the active organization from the server-side session and sets this
context only after membership validation. SQLAlchemy's `after_begin` hook
reapplies the session's tenant context after each transaction boundary, while
connection return/commit/rollback clears PostgreSQL's transaction-local value.
Document chunking, embedding, persistence, retrieval, and governance services
also set context from their trusted `organization_id` argument. Background
workers must process one organization per transaction and call
`set_organization_context(db, organization_id)` before their first tenant
table query; never accept this value from a model or end-user payload.

### 14.5 Security integration tests (item 20)

- `tests/integration/test_database_security_postgres.py` connects as the
  runtime application role and checks fail-closed behavior with no tenant,
  denial for another tenant, visibility for the owning tenant, decision-table
  grants, and runtime-role attributes/ownership.
- `tests/integration/test_document_retrieval_authorization_postgres.py`
  additionally verifies the append-only trigger rejects UPDATE and DELETE.
- `tests/test_tenant_context.py` checks that tenant context is stored on the
  SQLAlchemy session and bound as a parameter.

Run after pulling the branch and applying the migration to the dedicated test
database only:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend

# Review role configuration first; this is read-only by default.
uv run python scripts/audit_database_security.py

# Apply schema changes only to the isolated test DB after reviewing Alembic
# current/head and confirming the configured migration connection target.
DATABASE_NAME=enterpriseflow_portfolio_test_db uv run alembic upgrade head

# PostgreSQL integration tests use both migration and runtime credentials.
EF_RUN_POSTGRES_INTEGRATION=1 uv run pytest -q \
  tests/integration/test_database_security_postgres.py \
  tests/integration/test_document_retrieval_authorization_postgres.py

uv run pytest -q tests/test_tenant_context.py
```

Do not run the migration or the script against the application database as
part of this task. The runtime role must be distinct from the migration role.
The test fixture verifies that the configured runtime login is not a table
owner, SUPERUSER, database/role creator, or RLS bypass role. If these checks
fail, stop and correct the role provisioning separately; do not weaken RLS.

**Validation status:** implementation and tests are committed to GitHub;
migration execution, role audit output, Ruff, focused PostgreSQL tests, and
full backend regression remain pending local operator validation.
