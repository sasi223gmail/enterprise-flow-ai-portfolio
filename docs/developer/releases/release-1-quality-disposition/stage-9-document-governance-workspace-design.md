# Stage 9 — Document Intake and Governance Workspace Design

**Target branch:** `feature/stage-9-document-governance-workspace`  
**Parent:** PR #8 head `bf4f89f5e9d82a6a95422341f8473653f5bf2136`  
**Scope:** MQT quality documents only. No document uploads, ingestion, approval, revocation, or database changes are performed by this design record.

## 1. Objective

Add a first-party browser workflow for authorized quality users to register and upload a quality document, inspect its immutable versions and processing status, and allow a separately authorized human document governor to approve or revoke the exact versioned chunk set for RAG retrieval.

The UI must expose lifecycle state and provenance; it must not imply that upload or successful embedding makes a document retrievable.

## 2. Existing foundation to reuse

The current branch already contains:

- Logical documents in `documents.documents`.
- Immutable file/version metadata in `documents.document_versions`, including storage provider/key, original filename, media type, byte size, SHA-256, uploader and scan status.
- Extraction attempts in `documents.document_extractions`, including profile, idempotency, worker lease, result/validation metadata and extracted-text storage key.
- Versioned MQT quality chunk sets and embeddings in `documents.document_chunk_sets` and associated chunk/embedding records.
- Append-only human retrieval governance decisions, with exact chunk-set approval/revocation and facility-scoped `documents.rag.approve` / `documents.rag.revoke` permissions.
- Existing chunking, embedding and retrieval services.

Do not introduce a parallel document, extraction, chunk, embedding, or governance model.

## 3. API surface

Add a dedicated authenticated router under `/api/v1/documents` with the following capabilities:

| Method | Route | Purpose | Required permission |
|---|---|---|---|
| GET | `/quality` | List MQT quality documents and lifecycle summaries within tenant/facility scope | document read/list permission |
| POST | `/quality` | Create logical document + immutable first version from multipart upload | document upload permission |
| GET | `/quality/{document_id}` | Read document metadata, versions, extraction/chunk/embedding and governance state | document read permission |
| POST | `/quality/{document_id}/versions` | Upload a new immutable version | document upload permission |
| POST | `/quality/{document_id}/versions/{version_id}/process` | Request extraction, chunking and embedding for an eligible version | document process permission |
| POST | `/quality/chunk-sets/{chunk_set_id}/approve` | Append human approval for the exact eligible chunk set | existing `documents.rag.approve` |
| POST | `/quality/chunk-sets/{chunk_set_id}/revoke` | Append human revocation for the currently approved chunk set | existing `documents.rag.revoke` |

All endpoints must derive organization, membership and facility from the authenticated principal and database-resolved resources. Never trust organization, uploader, facility, or governor IDs from the request body. Every unsafe browser request must use the existing CSRF protection. Upload/process actions must be idempotent and return explicit lifecycle states.

The read API must expose only safe metadata and processing diagnostics. It must never return storage keys, raw object URLs, extracted text, embeddings, credentials, or internal filesystem paths.

## 4. Upload and storage safety

- Accept PDF as the initial supported format; reject unsupported media types and mismatched file signatures.
- Enforce a configurable maximum upload size before buffering the entire file.
- Generate storage keys server-side; never use the submitted filename as a path.
- Compute SHA-256 server-side and persist exact byte count, media type, filename metadata and uploader.
- Keep uploaded content private and inaccessible through static web paths.
- Store new versions in `PENDING_SCAN`; do not mark them `AVAILABLE` or permit processing/retrieval until an actual malware/content scan integration reports a clean result.
- Use a storage-provider interface. Local private storage may be used for development/tests only. Production deployment must configure a private object-storage provider, encryption, retention, backup and access logging.
- Compensate for partial failures: do not commit a database version that points to a missing object; clean up an uploaded object if the database transaction fails.
- Do not log file contents, secrets, storage credentials, or raw signed URLs.

**Production gate:** the current repository has metadata fields for storage provider/key, but no production object-storage adapter or malware scanner was found in the inspected Stage 9 implementation. These are prerequisites for enabling production uploads. The API must fail closed when the configured production storage/scanning capability is absent.

## 5. Processing lifecycle

Processing must reuse the existing extraction artifact, text reader, chunker, embedding gateway and persistence services. Keep the lifecycle explicit:

1. `PENDING_SCAN` — uploaded, not yet cleared for processing.
2. `AVAILABLE` — scanner cleared the exact version.
3. `PENDING/RUNNING` extraction — record an idempotent extraction attempt.
4. `SUCCEEDED` extraction — validate extracted text and provenance.
5. `CHUNKED` — create a new immutable MQT_QUALITY chunk set for that extraction/version.
6. `EMBEDDED` — persist Gemini `gemini-embedding-2` embeddings at the configured 768 dimensions.
7. `PENDING GOVERNANCE` — human review is required.
8. `APPROVED` or `REVOKED` — append-only decision for the exact chunk set.

Failed, partial, cancelled, quarantined or rejected artifacts must remain non-retrievable. Reprocessing creates a new extraction/chunk-set lineage; it must not mutate prior approved chunk sets or their provenance.

## 6. Human governor controls

The workspace must display the exact document title, version/revision, facility, source metadata, SHA-256 fingerprint (shortened for display with copy option), extraction status, chunk count, embedding model/status, and chunk-set ID.

Before approval, show the extracted text/chunks and provenance for review, plus an explicit reason field. Approval is enabled only when the exact chunk set is complete, embedded, in the authenticated user's authorized facility, and the current user has the approval permission. Revocation requires a reason and is available only for a currently approved chunk set. The audit history is read-only and append-only.

Uploaders and governors are distinct capabilities; do not grant approval automatically to the uploader. Do not auto-approve on upload, extraction, chunking, embedding, or registration.

## 7. Frontend workspace

Add a separate **Quality Document Governance** workspace reachable from the existing application navigation. It should include:

- Document register with filters for status, facility, document type and updated date.
- Upload form with metadata and clear MQT quality scope.
- Document detail view with immutable version timeline.
- Processing timeline with actionable errors and retry only where safe/idempotent.
- Chunk preview and provenance.
- Separate governor review panel for approve/revoke, guarded by permissions and exact chunk-set eligibility.
- Governance decision history.
- Explicit read-only/AI-use warning and synthetic-data labels where applicable.

The page must reuse the existing Entra session, API client, CSRF handling, visual language and authorization model. Do not add a second authentication mechanism or expose direct storage URLs.

## 8. Permission catalogue

Add explicit permissions for document list/read, upload and processing. Reuse the existing `documents.rag.approve`, `documents.rag.revoke` and `documents.rag.retrieve` permissions for governance and retrieval. Register new permissions in the central permission catalogue and ensure role/seed assignment is explicit; do not silently grant permissions to existing roles.

## 9. Test and release gates

- Unit tests: upload validation, MIME/signature validation, size limits, generated storage keys, SHA-256, cleanup on transaction failure, idempotency and fail-closed storage/scanner behavior.
- API tests: unauthenticated/CSRF failures, tenant isolation, facility scope, permission checks, cross-tenant document/version/chunk-set IDs, unsafe client-supplied organization/uploader/facility fields, and no raw storage metadata leakage.
- Lifecycle tests: pending scan cannot process; scanner rejection cannot process; clean scan permits extraction; extraction failure/partial cannot chunk; chunking failure cannot embed; embedding failure cannot approve; approval requires exact embedded chunk set; revocation removes it from retrieval.
- UI tests: upload validation, version history, processing states, chunk preview, governor review, disabled actions without permissions, approval/revocation reasons and audit history.
- End-to-end: upload a synthetic test-only PDF into the isolated E2E database/storage, scan it with a deterministic test scanner, extract/chunk/embed, approve as a separately authorized test governor, verify TC-49-style retrieval, revoke, then verify abstention.
- CI must use isolated test storage and test database. No CI or local E2E workflow may upload or seed synthetic documents into `enterpriseflow_portfolio_db`.
- Keep the two currently parked browser failures visible as known follow-ups; they are not evidence of document-workspace completion.

## 10. Change control and implementation sequence

1. Implement and test the storage/scanning abstractions and permission catalogue.
2. Implement authenticated document upload/list/detail/version APIs with fail-closed production configuration.
3. Connect processing requests to the existing extraction/chunk/embedding services.
4. Implement governor approve/revoke APIs by reusing the existing append-only governance service.
5. Build the Quality Document Governance frontend workspace.
6. Add isolated test storage, deterministic scanner, API/UI tests and CI.
7. Run local operator acceptance against `enterpriseflow_portfolio_test_db` and isolated test storage.
8. Only after review, prepare a production deployment plan.

No new migration is assumed by this design. If implementation proves a schema change is required, stop and request explicit approval before creating or applying a migration. Do not alter the generated initial migration, reset either database, or seed production data.
