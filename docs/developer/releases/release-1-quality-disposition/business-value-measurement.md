# Business Value Measurement — Demonstration Framework

**Release:** Release 1 — AI-Assisted Manufacturing Quality Disposition  
**Capability:** Business Value & Outcomes Measurement  
**Status:** Offline technical and operational metrics aggregation, report CLIs, unit tests, deterministic 50-case frontend evaluation, and live Entra/Gemini evaluation instrumentation implemented; human workflow timing and customer outcome collection remain out of scope  
**Data classification:** Synthetic portfolio demonstration data only

## Purpose

EnterpriseFlow AI is a portfolio demonstration, not a deployed customer engagement. This framework demonstrates how the project would establish, measure, and communicate business outcomes during a future customer pilot without claiming customer-validated ROI.

It separates three evidence classes:

1. **Measured technical results** — values observed from repeatable tests or instrumented runs in the portfolio environment.
2. **Illustrative business scenarios** — calculations based on explicitly stated synthetic assumptions. These are estimates, not observed savings.
3. **Customer-validated outcomes** — results measured with an actual customer's agreed baseline, workflow, users, and operating conditions. EnterpriseFlow AI currently has no such customer evidence.

Every report, dashboard, screenshot, and presentation must label which class a value belongs to. Synthetic Northstar Chocolate Manufacturing Group records are demonstration data and must never be presented as a real customer or production deployment.

## Why this capability matters for FDE delivery

A Forward Deployed Engineer must connect a technical solution to the operating problem it is intended to improve. That requires agreeing on the workflow boundary, defining a baseline, deciding what evidence can be collected, and separating observed outcomes from assumptions.

This framework makes that discipline part of the application engineering work:

1. **Define success before measuring it.** Specify the user workflow, case boundary, expected evidence, and acceptance criteria.
2. **Instrument the technical path.** Measure response behavior, retrieval, citations, provider outcomes, and evaluation-set performance where those observations are available.
3. **Measure the human workflow separately.** Capture comparable manual and AI-assisted preparation durations, evidence completeness, escalations, and user acceptance only when actually observed.
4. **Communicate evidence honestly.** Report measured technical results, illustrative assumptions, and customer-validated outcomes as separate categories.
5. **Prepare for a customer pilot.** Agree the baseline, sampling method, data governance, success criteria, and review process with the customer before making impact claims.

The portfolio demonstrates the measurement design and aggregation tooling. It does not contain customer-validated outcomes.

## Outcomes framework

### A. Technical quality and reliability

| Metric | Definition | Measurement method | Reporting rule |
|---|---|---|---|
| Assistant response latency | Elapsed time from accepted request to completed response | Server-side request timing; report median and p95 with sample count | Separate model/provider time from total API time where available |
| Retrieval success | Test cases where the expected eligible source is retrieved | Deterministic evaluation set with expected source IDs | Report numerator, denominator, scope, and exclusions |
| Citation validity | Returned citations that resolve to retrieved evidence and valid source metadata | Citation validator plus sampled manual review | Do not equate valid citations with complete evidence |
| Evidence coverage | Expected relevant evidence items found / expected relevant evidence items in a test case | Curated expected-evidence set | Report per scenario and aggregate; explain expected-set limitations |
| Evaluation pass rate | Cases meeting all predefined acceptance assertions / evaluated cases | Versioned golden evaluation set | Publish test-set version, run date, and pass criteria |
| Provider failure rate | Requests ending in provider timeout/error / provider attempts | Sanitized operational telemetry | Exclude secrets and raw document content from telemetry |

An offline evaluation-run aggregator is implemented at `backend/src/enterprise_flow_ai_api/services/mqt/quality_business_metrics.py`, with a CLI at `backend/scripts/report_quality_business_metrics.py`. It calculates latency median/p95, retrieval success, expected-evidence coverage, citation validity, evaluation pass rate, and provider failure rate from sanitized, versioned evaluation records. A deterministic 50-case Playwright suite now produces a compatible frontend evaluation-run JSON file. Because its API responses are mocked, that run measures frontend regression pass rate and browser test duration only; retrieval, evidence, citation, and provider metrics remain unavailable. It does not collect live application telemetry or call the AI provider. Historical test counts are not substitutes for these measurements.

### Offline evaluation-run report

The first implementation increment is intentionally non-persistent and offline. It aggregates a sanitized JSON evaluation run; it does not instrument HTTP requests, query PostgreSQL, call Gemini, or write application data.

Run from the backend directory:

```bash
uv run python scripts/report_quality_business_metrics.py path/to/evaluation-run.json
uv run python scripts/report_quality_business_metrics.py path/to/evaluation-run.json --output path/to/report.json
uv run pytest tests/test_quality_business_metrics.py
```

The input contract is versioned by `evaluation_set_version` and tied to a source `commit_sha`. Each case contains only a case identifier and measurement outcomes; do not include raw prompts, retrieved document text, secrets, or personal data.

Example input shape:

```json
{
  "run_id": "northstar-mqt-eval-001",
  "evaluation_set_version": "mqt-quality-v1",
  "commit_sha": "source-commit-sha",
  "run_at": "2026-12-08T14:00:00Z",
  "cases": [
    {
      "case_id": "approved-specification-001",
      "latency_ms": 842.5,
      "expected_source_ids": ["NS-CHIPS-SPEC-001"],
      "retrieved_source_ids": ["NS-CHIPS-SPEC-001"],
      "citations": [{"valid": true}],
      "passed": true,
      "provider_attempted": true,
      "provider_succeeded": true
    }
  ]
}
```

Metric interpretation:

- Retrieval success is the share of cases with a non-empty expected-source set for which every expected source was retrieved.
- Evidence coverage is the number of expected source items retrieved divided by the number of expected source items across the run.
- Citation validity is valid returned citations divided by all returned citations. A run with no citations reports this metric as unavailable (`null`).
- Evaluation pass rate is passed cases divided by all evaluated cases.
- Provider failure rate is failed provider attempts divided by all provider attempts.
- Latency median and p95 use only cases with a recorded non-negative `latency_ms`; p95 uses the nearest-rank method.

The generated report labels itself `MEASURED_EVALUATION_RUN` and includes limitations. It is measured only as an evaluation-run result; it is not a customer outcome, customer ROI, or proof of production reliability. The values are only as representative as the test set and the measurements supplied to the report generator.
### 50-case frontend evaluation suite

The isolated Playwright evaluation contains 40 Unified Quality Team Agent cases and 10 Sample Investigation cases. It stubs authentication, customer lookup, and API responses; it does not require Entra sign-in, a running backend, Gemini credentials, or a database.

See [frontend evaluation instructions](../../../../frontend/e2e/QUALITY_EVALUATION.md). Run from `frontend/e2e/`:

```bash
npx playwright test --config=playwright.evaluation.config.ts
```

The custom reporter writes `test-results/quality-agent-evaluation.json`. Run the existing metrics CLI against that file from `backend/`:

```bash
uv run python scripts/report_quality_business_metrics.py ../frontend/e2e/test-results/quality-agent-evaluation.json
```

This is a mocked frontend regression run, not a live AI-quality benchmark. It intentionally reports no retrieval success, evidence coverage, citation validity, or provider reliability values. The existing authenticated E2E suite and its live Gemini scenarios remain separate and must be run against the guarded test environment.

## B. Operational business impact (offline aggregation implemented)

Use a documented scenario to illustrate how a future customer pilot could compare manual and AI-assisted preparation.

| Metric | Definition |
|---|---|
| Manual baseline duration | Assumed or later customer-measured elapsed staff time for the defined manual tasks |
| AI-assisted preparation duration | Measured or assumed staff time spent using the assistant to gather and review evidence |
| Potential time difference | Manual duration minus AI-assisted preparation duration |
| Potential time reduction | Potential time difference divided by manual duration |
| Monthly capacity value | Potential time difference per case × assumed case volume × assumed loaded labor rate |

For portfolio scenarios, every input must be visibly labelled **assumption**. The result must be labelled **illustrative capacity value**, not realized savings, cash savings, cost reduction, or customer ROI.

The comparison must use the same workflow boundary. AI response latency alone is not the same as end-to-end investigation preparation time. Human review and formal disposition decision time remain in the workflow and must not be omitted to inflate the result.

### C. Adoption and customer outcomes

The following require a real customer pilot or an explicitly identified simulated usability exercise:

- Active and repeat users.
- User-reported usefulness and trust.
- Investigation turnaround under agreed operating definitions.
- Actual staff time recovered.
- Verified financial impact.
- Changes in quality outcomes or nonconformance recurrence.

Do not publish customer adoption, customer satisfaction, defect reduction, or financial-savings claims based on synthetic data or developer-only testing.

## Implemented operational business-impact layer

The operational layer is implemented independently from the technical evaluation aggregator:

- Service: `backend/src/enterprise_flow_ai_api/services/mqt/quality_business_impact.py`
- Unit tests: `backend/tests/test_quality_business_impact.py`
- CLI: `backend/scripts/report_quality_business_impact.py`

It consumes sanitized per-investigation records and performs pure aggregation. It does not call the backend API, Gemini, or PostgreSQL and does not persist results.

### Operational input contract

The JSON document contains run metadata (`run_id`, `workflow_version`, `commit_sha`, `run_at`) and a non-empty `investigations` array. Each investigation may provide:

| Field | Meaning / validation |
|---|---|
| `investigation_id` | Required non-empty identifier; do not put names or personal data here |
| `manual_baseline_minutes` | Manual preparation duration; must be greater than zero when supplied |
| `assisted_preparation_minutes` | AI-assisted preparation duration; must be supplied together with manual duration |
| `evidence_required_count` | Non-negative integer from the agreed evidence checklist |
| `evidence_available_count` | Non-negative integer; cannot exceed required count |
| `human_escalated` | Boolean or null when not observed |
| `user_accepted` | Boolean or null when not observed |
| `ai_cost_usd` | Optional non-negative per-investigation AI cost |
| `staff_labor_cost_usd` | Optional non-negative staff labor cost for the same workflow boundary |
| `cost_measurement_class` | `MEASURED` or `ESTIMATED` when a cost is supplied; a run cannot mix the two classes |

The synthetic example at `backend/tests/fixtures/quality_business_impact_example.synthetic.json` can be used to exercise the report CLI locally; its durations and costs are illustrative test data, not measured workflow results. The report calculates total and average time difference, time-saved rate, evidence completeness, escalation rate, user acceptance rate, average AI cost, average staff labor cost, and average combined cost for cases that include both cost inputs. Missing observations are excluded from the relevant denominator; a metric with no observations is `null`, not zero. Negative time saved is preserved to show when the assisted workflow takes longer.

Cost fields are optional. Combined cost is calculated only when both AI and staff cost are present for a case. A run cannot mix measured and estimated cost classes. Do not label estimated token costs or assumed labor costs as measured.

Run from `backend/`:

```bash
uv run python scripts/report_quality_business_impact.py path/to/operational-run.json
uv run python scripts/report_quality_business_impact.py path/to/operational-run.json --output path/to/impact-report.json
uv run pytest tests/test_quality_business_impact.py
uv run python scripts/report_quality_business_impact.py tests/fixtures/quality_business_impact_example.synthetic.json
```

### Separate illustrative capacity calculator

The CLI can optionally include a separate scenario. All four assumptions are required:

```bash
uv run python scripts/report_quality_business_impact.py path/to/operational-run.json \\
  --illustrative-capacity \\
  --manual-baseline-minutes 90 \\
  --assisted-preparation-minutes 30 \\
  --investigations-per-month 100 \\
  --loaded-labor-rate-usd-per-hour 50
```

The scenario is labelled `ILLUSTRATIVE_ASSUMPTION` and reports monthly and annual illustrative capacity value. It is not mixed into the measured operational metrics and must not be described as realized savings, cost reduction, or customer ROI.

### Business-impact test coverage

The unit suite covers:

- Aggregation of manual and assisted durations, including total, average, and percentage time difference.
- Negative time saved when assisted preparation takes longer.
- Evidence completeness and rejection of impossible evidence counts.
- Escalation and acceptance rates with unobserved cases excluded.
- AI, staff, and combined per-investigation costs.
- Consistent measured-versus-estimated cost classification.
- Null results when there are no observations.
- Invalid and incomplete input rejection.
- Assumption-only monthly and annual capacity calculations and invalid assumption rejection.

## Technical measurement layer test coverage

The technical aggregator tests cover:

- Median and nearest-rank P95 latency.
- Retrieval success requiring every expected source for a case.
- Evidence coverage as a separate metric from retrieval success.
- Citation validity and evaluation pass rate.
- Provider attempts, failures, and failure rate.
- Empty metric denominators represented as null.
- Invalid latency, source IDs, citations, pass outcomes, and provider outcomes.

The 50-case Playwright suite remains a separate mocked frontend regression suite. It is not a live retrieval, citation, Gemini, or workflow-efficiency evaluation.

## FDE measurement-to-value workflow

| Step | Required activity | Evidence produced |
|---|---|---|
| 1. Baseline | Agree the manual workflow, start/end points, case mix, and baseline observation method | Defined baseline and measurement protocol |
| 2. Technical evaluation | Version the test set and record observed request, retrieval, citation, and provider outcomes | Technical evaluation report tied to a commit and evaluation-set version |
| 3. Assisted workflow observation | Record comparable staff preparation time and evidence review for each eligible case | Sanitized per-investigation operational records |
| 4. Interpret | Separate observed measurements from estimates and disclose missing denominators | Technical report, operational report, limitations |
| 5. Validate with customer | Review method and outcomes with customer stakeholders against agreed success criteria | Customer-approved pilot findings, if a real pilot occurs |

This sequence is a recommended future customer-pilot method. The portfolio currently implements offline aggregation and evaluation tooling; it does not claim that a customer pilot or baseline study has occurred.

## Measurement-layer boundary

- **Technical layer:** evaluates the assistant response and evidence behavior.
- **Operational layer:** evaluates the human workflow around investigation preparation.
- **Illustrative scenario:** applies assumptions to a hypothetical case volume and labor rate.
- **Customer-validated outcomes:** remain unavailable until a real customer pilot establishes a baseline and approves measurement.

Do not substitute backend response latency for investigation preparation time. Do not infer user acceptance from a successful HTTP response or a passing browser test. Do not infer an investigation was completed from an assistant response. The operational input records must come from an explicitly defined, repeatable timing and review process.

## Demonstration scenario

The initial scenario is a synthetic failed-sample investigation for Northstar Chocolate Manufacturing Group.

The demonstration may compare a documented manual-workflow assumption with a separately timed AI-assisted evidence-preparation exercise. It may use the existing synthetic sample, batch, measurement, nonconformance, hold, and approved-document evidence already available in the test environment.

The scenario must preserve the product boundary:

- The Quality Team Agent provides read-only investigation assistance.
- The assistant does not create or approve a disposition, change test results, or release a hold.
- A human remains responsible for formal quality decisions.
- Missing, inaccessible, unapproved, or conflicting evidence must remain visible as a limitation or evidence gap.

No synthetic result may be described as a measured customer outcome.

## Illustrative calculation — example only

The following values demonstrate the calculation and are not EnterpriseFlow AI measurements:

| Input | Example assumption |
|---|---:|
| Manual evidence-preparation time per investigation | 90 minutes |
| AI-assisted evidence-preparation time per investigation | 30 minutes |
| Illustrative time difference | 60 minutes |
| Investigations per month | 100 |
| Loaded labor rate | $50/hour |
| Illustrative annual capacity value | $60,000 |

Calculation:

- Time difference per investigation = 90 − 30 = 60 minutes = 1 hour.
- Monthly capacity value = 100 × 1 hour × $50 = $5,000.
- Annualized illustrative capacity value = $5,000 × 12 = $60,000.

This is a theoretical capacity-value calculation. It assumes the volume, time difference, and labor rate remain constant for twelve months and that recovered staff capacity can be productively redeployed. It is not proof of cash savings or ROI and excludes implementation, model, hosting, support, change-management, and other operating costs.

## Measurement and data principles

1. Prefer automated, timestamped measurements for technical latency and evaluation execution.
2. Record measurement definitions, units, run date, sample size, scenario, and evaluation-set version.
3. Distinguish server-observed duration from user-reported task duration.
4. Do not infer investigation completion from an assistant response event.
5. Do not log raw prompts, retrieved document text, secrets, or unnecessary personal data to support business metrics.
6. Keep organization and facility scope aligned with existing authorization boundaries.
7. Do not introduce a new database schema or persistent analytics store until metric ownership, retention, access, and privacy requirements are reviewed.
8. Do not mutate quality records or governance state to generate measurement data.
9. Clearly label measured, assumed, calculated, and customer-validated values in all user interfaces and reports.

## Proposed delivery increments

### Increment 1 — Measurement contract

- Agree on definitions and reporting boundaries for the technical metrics.
- Define a small versioned evaluation set with expected evidence and acceptance assertions.
- Document one repeatable synthetic workflow scenario and its manual-task assumptions.
- Produce a report template that labels measured results separately from illustrative calculations.

### Increment 2 — Technical instrumentation and evaluation

- Add or reuse privacy-conscious request timing and provider outcome telemetry.
- Capture retrieval and citation evaluation outcomes in test/evaluation runs.
- Report median and p95 latency, evaluation pass rate, retrieval success, evidence coverage, and citation validity with denominators.
- Validate metrics against known test cases.

### Increment 3 — Demonstration report

- Present technical measurements from a named run and commit.
- Present the synthetic workflow scenario and assumptions separately.
- Calculate illustrative capacity value without describing it as realized savings.
- Explain limitations and the customer-pilot measurement plan.

### Increment 4 — Future customer pilot (out of current demo scope)

- Agree with customer stakeholders on workflow boundaries and baseline method.
- Establish customer-approved data collection, privacy, and retention.
- Measure comparable manual and AI-assisted workflows.
- Validate adoption and financial outcomes with the customer.
- Obtain customer approval before publishing any customer-derived result.

## Acceptance criteria for this portfolio capability

- [x] All reported metrics have definitions, units, and a documented source.
- [x] Technical metrics are generated from repeatable evaluation runs or instrumented live test runs, not hardcoded sample values.
- [x] Evaluation results include test-set version, run date, sample count, and metric numerators/denominators.
- [x] Evidence coverage and citation validity are reported as separate measures; retrieval is counted only when observed.
- [x] Synthetic scenario inputs are explicitly labelled assumptions.
- [x] Illustrative capacity value is not called actual savings, ROI, or customer benefit.
- [x] No real customer, user adoption, satisfaction, or production outcome is implied.
- [x] AI-assisted preparation time is not confused with total investigation or disposition time.
- [x] Human review and approval boundaries remain unchanged.
- [x] No database migration, schema change, quality-record mutation, or document-governance change is required for this measurement capability.

## Current status and change control

The offline technical aggregator, operational business-impact aggregator, both report CLIs, focused unit tests, deterministic 50-case frontend regression suite, and separate live Entra/Gemini browser evaluation are implemented. The mocked Playwright reporter assembles sanitized case outcomes and browser test durations. The live reporter records browser-observed API and browser end-to-end latency, provider/model outcomes, citation metadata, and the exact retrieved document chunk-set UUIDs returned by the backend. Retrieval observations are kept separate from citation coverage; missing retrieval telemetry remains unavailable rather than being inferred from citations.

Server-side request timing, automated human workflow timing/acceptance collection, a dashboard, persistent metrics tables, and customer analytics are not implemented. The operational aggregator accepts explicitly classified sanitized records but does not collect workflow events itself. Do not describe mocked frontend results as production telemetry or any portfolio measurement as a customer outcome.

The first implementation decision should be limited to the technical measurements that can be produced from existing request traces and evaluation runs. Any new persistence, dashboard, or workflow instrumentation should be separately scoped and reviewed before implementation.

No database migration, schema change, seed/reset operation, document approval/revocation, quality-record mutation, disposition action, or hold release is authorized by this framework.


## Live Entra/Gemini browser evaluation

A separate live Playwright evaluation is implemented at frontend/e2e/playwright.live.config.ts. It reuses the real interactive Entra authentication setup and calls the actual backend assistant endpoint without route mocks. It remains separate from the 50-case mocked regression suite.

The live run captures API request latency and browser end-to-end latency independently, along with actual provider/model metadata, retrieved chunk-set UUIDs, citation metadata, expected evidence IDs, and per-case pass/fail. The API returns retrieved chunk-set UUIDs separately from citations; generated citation markers such as `S1` are not retrieval identifiers. API latency includes the complete backend request path and must not be described as Gemini-only latency.

See frontend/e2e/QUALITY_LIVE_EVALUATION.md for guarded-environment prerequisites, local case configuration, execution, and reporting. Live cases must use read-only synthetic records and documents already approved through the application governance workflow. No test automatically changes governance or quality state.
