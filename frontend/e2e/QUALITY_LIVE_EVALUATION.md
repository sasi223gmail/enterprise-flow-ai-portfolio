# Quality Team Agent — live browser evaluation

This suite is separate from the 50-case mocked frontend regression suite. It uses the real Entra authentication setup, browser, frontend, backend assistant endpoint, Gemini provider, and governed retrieval path. It does not intercept or mock authentication, assistant, or retrieval requests.

## Measurements

- API request latency: browser-observed duration from the actual POST request start until its response. This includes authorization, evidence assembly, retrieval, model orchestration, and response serialization. It is not Gemini-only latency.
- Browser end-to-end latency: duration from the submit click until the returned answer is rendered.
- Provider/model: captured only from the actual backend response. Provider attempts are counted only when provider metadata is returned or a provider execution timeout/failure response (HTTP 502/504) is observed.
- Retrieval: the API returns the exact retrieved document chunk-set UUIDs as `retrieved_source_ids`. These are captured independently of citations; citation markers such as `S1` are not treated as retrieval identifiers.
- Citations: returned citation metadata is validated structurally for source ID, document identity/title/version, chunk ID, and chunk-set ID. Structural validity is not proof of semantic relevance or completeness.
- Evidence coverage and retrieval success: calculated only when expected source IDs (the exact chunk-set UUIDs) have been curated for the case and retrieval was observed. If the API does not return retrieval IDs, these metrics remain unavailable rather than recording a false failure.

Raw questions, answers, retrieved document text, cookies, tokens, and user identity are not written to the evaluation JSON.

## Preconditions

1. Start the backend with the normal local development instructions and verify it is reachable.
2. The frontend is normally available at http://localhost:5173; the Playwright config starts or reuses Vite.
3. Use the designated Entra test identity with quality-read and document-retrieval permissions.
4. Ensure the guarded local database contains the intended synthetic sample/batch and applicable documents that have been extracted, embedded, approved through the application governance workflow, and authorized for the signed-in facility.
5. Confirm Gemini is configured in the backend environment.
6. Confirm the Entra identity has facility access to the selected sample/batch and approved document.

This suite is read-only. It does not seed or reset data, approve/revoke documents, mutate measurements, propose/approve dispositions, place/release holds, or run migrations. Missing approved evidence must be reported as a test failure for grounded-answer cases; the test never approves data automatically.

## Configure live cases

From frontend/e2e, copy live-evaluation-cases.example.json to live-evaluation-cases.json. The latter is ignored by Git.

Edit the local cases file:
- Replace the sample and batch identifiers if those examples are not present in your guarded database.
- Set expected_source_ids to the exact retrieved document chunk-set UUIDs expected for each case. Do not use citation markers (for example, `S1`) or document titles. Empty arrays are permitted for an initial connectivity run, but retrieval success and evidence coverage will be null until expected IDs are supplied.
- Keep expected_provider set to gemini for scenarios intended to verify Gemini execution.
- For approved-document or specification-grounded answers, use expected_status ANSWERED and minimum_citations 1. These answers must cite approved document sources.
- For operational sample/batch summaries grounded in authorized MQT records, use expected_status ANSWERED and minimum_citations 0. These cases may legitimately return no document citations: retrieved document chunks do not become citations unless the answer explicitly cites their source markers. Do not weaken the citation requirement for specification, requirement, or document-derived claims.
- For a deliberate no-approved-evidence scenario use expected_status INSUFFICIENT_EVIDENCE, expected_provider null, and minimum_citations 0.

The checked-in example keeps a citation requirement for the approved-quality question and sets the two operational MQT summary cases to zero minimum citations. The example uses synthetic Northstar identifiers and is not a guarantee that these records or approved documents exist in every database.

## Run the live suite

From frontend/e2e:

    npm install
    npx playwright install chromium
    npx playwright test --config=playwright.live.config.ts

On first run, Playwright opens a visible Chromium browser for Entra sign-in. It saves the authenticated browser state to playwright/.auth/user.json and reuses it until the session expires. The auth state is ignored by Git and must never be committed. The backend must already be running.

Optional environment variables:
- PLAYWRIGHT_BASE_URL: frontend URL; defaults to http://localhost:5173.
- QUALITY_LIVE_CASES_FILE: local case file; defaults to live-evaluation-cases.json.
- QUALITY_LIVE_EVAL_OUTPUT: sanitized output path; defaults to test-results/quality-agent-live-evaluation.json.
- QUALITY_LIVE_EVALUATION_SET_VERSION: evaluation-set version label; defaults to mqt-quality-live-v1.
- GIT_COMMIT_SHA: commit SHA being evaluated; defaults to unknown.

## Generate the technical report

From backend:

    uv run python scripts/report_quality_business_metrics.py ../frontend/e2e/test-results/quality-agent-live-evaluation.json

The report includes separate API and browser latency distributions. The live reporter leaves the legacy latency_ms field null so that old mocked browser test durations cannot be mistaken for API latency.

## Interpretation and limitations

- A passing browser case is not evidence of customer acceptance, workflow time savings, or ROI.
- API latency is not Gemini-only model latency.
- Empty expected-source sets produce null retrieval/evidence metrics, not 100%.
- Citation metadata validity does not establish evidence completeness or semantic relevance.
- Provider/model metadata is not token usage or cost telemetry.
- The report describes this synthetic test environment and run, not customer outcomes.
