# Stage 9 — Document Governance Implementation Status

**Branch:** `feature/stage-9-document-governance-workspace`  
**Scope:** MQT quality documents only  
**Database changes:** None  
**Production upload enablement:** Not enabled

## Implemented in this increment

- Provider-neutral malware scanner protocol with explicit `CLEAN`, `INFECTED`, and `UNAVAILABLE` outcomes.
- Safe default scanner that always returns `UNAVAILABLE`; absence of a scanner cannot be interpreted as a clean scan.
- Bounded PDF upload validation for the initial `application/pdf` format.
- Server-computed byte count and SHA-256 digest.
- PDF signature validation independent of the client MIME declaration.
- Rejection of empty files, unsupported media types, oversize files, non-binary streams, and streams that violate the requested read bound.
- Focused test runner for the new intake foundation and existing private local storage adapter.

These are foundational components only. They do not yet expose an upload API or make a document eligible for extraction.

## Files added or changed

| File | Change |
|---|---|
| `backend/src/enterprise_flow_ai_api/storage/scanning.py` | New malware scanning contract and fail-closed default |
| `backend/src/enterprise_flow_ai_api/storage/__init__.py` | Export scan contract |
| `backend/src/enterprise_flow_ai_api/services/documents/upload_validation.py` | New bounded PDF validation and integrity metadata |
| `backend/tests/test_document_scanning.py` | Scanner fail-closed test |
| `backend/tests/test_document_upload_validation.py` | PDF validation, size, signature, and bounded-stream tests |
| `backend/scripts/test_stage9_document_intake.sh` | Focused test runner |
| `backend/scripts/verify_stage9_document_governance_schema.py` | Read-only test-database schema and pgvector verifier |

## Local validation

Run from the repository root:

```bash
bash backend/scripts/test_stage9_document_intake.sh
```

Read-only database preflight (always targets `DATABASE_TESTDB_NAME`, not the portfolio database):

\`\`\`bash
cd backend
uv run python scripts/verify_stage9_document_governance_schema.py
\`\`\`

Equivalent direct command:

```bash
cd backend
uv run pytest -q \
  tests/test_document_upload_validation.py \
  tests/test_document_scanning.py \
  tests/test_document_storage.py
```

The authoring environment did not execute the project's local Python test suite. Run the commands locally and report the output before treating these tests as passing.

## Remaining implementation

1. Define explicit storage/scanner configuration and production readiness checks.
2. Implement the document intake service with generated opaque storage keys, compensation on database failure, and immutable `PENDING_SCAN` versions.
3. Implement authenticated, tenant- and facility-scoped document list/detail/upload/version/process APIs.
4. Connect extraction, chunking, and embedding to existing services without bypassing exact-version lifecycle gates.
5. Add governance decision APIs and read-only audit history using the existing append-only decision service.
6. Build the Quality Document Governance frontend workspace.
7. Add isolated test storage/scanner fixtures, API and component tests, and a browser acceptance workflow.
8. Add read-only database verification scripts for schema, lifecycle, and governance invariants.

## Safety gates

- No Alembic migration was created or applied.
- Do not modify the generated initial migration.
- Do not seed or mutate the portfolio database for this feature.
- Do not use local filesystem storage as a production provider.
- Do not mark a version `AVAILABLE` without an actual clean scanner result.
- Do not process a `PENDING_SCAN`, quarantined, rejected, partial, or failed artifact.
- Do not auto-approve a chunk set after embedding.
- Existing Stage 9 parked E2E failures remain separate follow-ups and are not marked resolved by this increment.
