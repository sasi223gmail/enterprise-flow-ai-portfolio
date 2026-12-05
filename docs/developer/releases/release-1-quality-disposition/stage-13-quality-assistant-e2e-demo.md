# Stage 13 — Quality Team Assistant End-to-End Demonstration

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Branch:** `feature/stage-13-quality-assistant-e2e-demo`  
**Status:** Read-only assistant smoke-test script committed; full business-flow demonstration and runtime validation pending  
**Depends on:** Stages 9–12

## 1. Outcome

Demonstrate the complete Release 1 journey: failed quality measurement → nonconformance and hold → approved MQT quality evidence → assistant investigation → human disposition proposal/approval → deterministic hold release.

## 2. Implemented demonstration support

Added `backend/scripts/smoke_test_quality_assistant_demo.py`. It is a read-only HTTP smoke test that:
- Authenticates using a pre-existing Entra application session supplied through environment variables.
- Confirms the sample inspection is FAILED.
- Confirms a nonconformance exists and the quality hold is ACTIVE.
- Calls the authenticated Quality Team Assistant endpoint.
- Requires an investigation citation and, by default, at least one approved MQT quality-document citation that also appears in the generated answer text.
- Prints the response, provenance, evidence gaps, provider/model, and trace ID without printing session or CSRF secrets.
- Does not create/modify quality data, submit a disposition, approve a disposition, release a hold, seed data, or reset a database.

## 3. Run the smoke test

Run from the repository's `backend` directory after the API is running and a synthetic failed-sample scenario plus an explicitly approved/embedded MQT quality document are available. The smoke test verifies that the answer itself cites a retrieved document source, not merely that a source was returned in metadata.

Ubuntu Bash:

```bash
export EF_DEMO_API_BASE_URL="http://localhost:8000"
export EF_DEMO_SESSION_COOKIE="<authenticated ef_session cookie>"
export EF_DEMO_CSRF_TOKEN="<matching ef_csrf token>"
export EF_DEMO_SAMPLE_NUMBER="SMP-BAT-2026-000125-001"
export EF_DEMO_REQUIRE_DOCUMENT_SOURCE="1"

uv run python scripts/smoke_test_quality_assistant_demo.py
```

The sample number above is an example from the repository's MQT demo seed conventions; verify that it exists in the target database before running the script. Do not copy real tokens into shell history, source control, screenshots, or logs.

## 4. Human disposition and hold-release demonstration

After the read-only assistant smoke test:
1. Review the assistant answer and its source references.
2. Use the existing authenticated quality disposition API/workflow to submit a proposal for the nonconformance.
3. Have the assigned authorized human reviewer make the approval/rejection decision through the existing decision endpoint.
4. Verify that only the deterministic disposition service releases the hold when all business and approval rules are satisfied.
5. Re-run the Sample Number investigation and verify disposition, approval, hold status, and audit/history evidence.

The assistant endpoint and tool registry intentionally expose no write operation. The smoke-test script never performs the human step.

## 5. Required environment and prerequisites

- Stages 9–12 merged or checked out as the cumulative feature branch set.
- PostgreSQL test/development database already migrated to the approved Stage 9 schema and pgvector readiness independently verified.
- MQT synthetic demo data provisioned through the repository's documented seed procedure.
- Exact document version successfully extracted, chunked, embedded with `gemini-embedding-2` (768 dimensions), and explicitly approved by an authorized human.
- Entra sign-in and active organization/facility permission assignments.
- Gemini text-generation and embedding credentials configured if using live provider calls.

No migration, extension installation, database reset, or seed `--apply` is authorized by this stage.

## 6. Acceptance criteria

- Failed inspection, nonconformance, and active hold are visible in the authorized investigation.
- Retrieval returns only latest-approved, active, embedded MQT chunks in organization/facility scope.
- Assistant answer uses verifiable citations and states evidence gaps.
- No AI tool can approve a disposition or release a hold.
- Human disposition decision is recorded through the existing workflow.
- Hold release occurs only through deterministic business rules after approval.
- Both approved-evidence and insufficient-evidence scenarios are demonstrated.
- Backend/frontend lint and tests plus PostgreSQL integration tests are run and their actual results recorded.
- The public portfolio summary reflects only capabilities actually implemented and demonstrated.

## 7. Current status and limitations

The smoke-test script and documentation are committed. It has not been executed in the user's environment. It verifies the assistant segment of the workflow against an already-created failed sample and active hold; it does not automate sample creation, inspection measurements, human disposition approval, or hold release. Those remain owner-operated demonstration steps using the existing quality APIs and workflow.

This stage is not a production certification. Deployment security, operational monitoring, live-provider reliability, recovery procedures, and production data controls require separate validation.
