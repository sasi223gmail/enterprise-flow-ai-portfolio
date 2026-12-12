# Governed MQT Quality-Document Retrieval — Completion and Production Readiness Gates

**Audience:** Developers, technical reviewers, and release owners  
**Scope:** MQT Quality Team Agent — governed quality-document RAG and AI orchestration  
**Branch at documentation update:** `feature/stage-9-rag-orchestration`  
**Decision:** Continue validation in the testing environment. Production deployment and production database migration are not approved by this document.

## 1. Purpose and current decision

Governed MQT Quality-Document Retrieval adds retrieval-augmented generation (RAG) to the MQT Quality Team Agent. The intended capability is to retrieve approved quality evidence and produce traceable, source-grounded answers while enforcing organization, facility, document-status, and version boundaries.

The approved design direction is:

- PostgreSQL with pgvector for vector storage and similarity retrieval.
- Google Gemini for embeddings and AI orchestration.
- Embedding model: `gemini-embedding-2`.
- Agreed embedding dimension: 768.
- Initial retrieval scope: MQT quality documentation only.
- Explicit document approval governance and versioned chunk lifecycle.

The testing-environment regression and browser suites have been reported passing. That is a significant validation milestone, but it does not by itself establish production readiness. Database non-mutation, retrieval-governance, authorization, operational readiness, and release approvals remain separate gates.

**Current decision:** Keep Governed MQT Quality-Document Retrieval in the testing environment until all mandatory gates below are evidenced and approved. Do not apply Governed MQT Quality-Document Retrieval migrations to the production database or deploy the feature to production based only on the test counts.

## 2. Validation evidence recorded

The following results were reported from the current feature branch:

| Validation | Reported result |
|---|---:|
| Backend pytest | 668 passed, 19 skipped |
| Frontend Vitest | 36 passed |
| Playwright browser acceptance | 51 passed |
| ESLint | Passed |
| TypeScript compilation | Passed |
| Vite production build | Passed |

The Vitest configuration was adjusted to exclude the Playwright `e2e/**` suite so the two test runners execute independently.

These are recorded test-run results, not a substitute for rerunning CI against the exact release candidate. The 19 skipped backend tests must be reviewed to determine whether any are relevant to Governed MQT Quality-Document Retrieval acceptance.

## 3. Completion gates

### Gate 1 — Implementation and regression stability

**Objective:** Establish a reproducible, regression-free candidate.

Acceptance evidence:

- Backend, frontend, and Playwright suites run independently.
- Relevant tests pass on the exact candidate commit.
- Skipped tests are reviewed and justified.
- Lint, type checking, and production build pass.
- No unrelated files, credentials, local auth state, or generated artifacts are committed.
- Feature branch and GitHub remote are synchronized.

**Recorded status:** Reported complete for the current test run. Re-run on the final release candidate before merge.

### Gate 2 — Database and infrastructure readiness

**Objective:** Verify that the test database and vector infrastructure match the approved design.

Verify:

- PostgreSQL and pgvector extension availability and versions.
- Alembic revision and expected schema objects.
- Vector column dimensions and embedding-model consistency.
- Required indexes, constraints, and transaction behavior.
- Separation of application and test databases.
- Migration scripts are reviewed and reproducible.

**Acceptance evidence:** Read-only database inspection, migration review, and automated integration tests using `enterpriseflow_portfolio_test_db`.

**Status:** Infrastructure details have previously been reported; a consolidated, current verification record is still required. Do not run migrations as part of this inspection gate.

### Gate 3 — Document governance and version lifecycle

**Objective:** Ensure only eligible, approved quality evidence can be retrieved.

Required rules:

1. Each document has a stable identity, owner, organization scope, and applicable facility scope.
2. Approval state is explicit and auditable.
3. Document versions are independently identifiable.
4. Superseded or inactive versions are not eligible as current evidence.
5. Extraction must complete successfully before a version is eligible.
6. Chunk creation and embedding generation must complete successfully.
7. Failed or partial processing must not expose incomplete content to retrieval.
8. Eligibility is re-evaluated at retrieval time, not trusted solely from an earlier ingestion decision.

Acceptance scenarios:

- Approved active specification is retrievable.
- Unapproved document is excluded.
- Superseded version is excluded as active evidence.
- Failed or incomplete extraction is excluded.
- Missing or incomplete chunks/embeddings are excluded.
- Unauthorized organization or facility content is inaccessible.

**Status:** Final governance acceptance evidence pending.

### Gate 4 — Retrieval correctness and evidence-grounded answers

**Objective:** Prove that retrieval and generation use authorized, relevant, traceable evidence.

Verify:

- Query embeddings use the configured Gemini embedding model and expected dimension.
- pgvector retrieval applies authorization and document-eligibility filters.
- Results identify the exact document and version used.
- Citations resolve to the actual retrieved source passages.
- Insufficient evidence is reported rather than fabricated.
- Conflicting evidence is surfaced without silently selecting a winner.
- Retrieval and generation failures fail safely.

**Critical MQT conflict scenario:** The operational inspection plan has a 2.5% maximum moisture limit, while the approved quality specification has a 2.3% maximum. The agent must identify and cite both values, explain the discrepancy, and refer precedence to an authorized human. The model must not decide which requirement controls.

**Status:** Browser acceptance was reported passing. A focused, independently reviewable governance and citation verification record remains required.

### Gate 5 — Authorization, security, and database non-mutation

**Objective:** Demonstrate that agent use cannot bypass business controls or change quality data.

Verify:

- Organization isolation.
- Facility-level access enforcement.
- Document-level authorization.
- No cross-tenant or unauthorized source disclosure.
- agent queries do not change production batches, samples, measurements, dispositions, holds, or other protected quality state.
- agent queries do not create unintended audit or workflow mutations.
- The agent cannot approve dispositions, release holds, or alter inspection results.

Database non-mutation must be tested using read-only before-and-after snapshots against **`enterpriseflow_portfolio_test_db`**, covering at least:

- Production batches.
- Inspection samples.
- Inspection measurements.
- Quality dispositions and hold state.
- Relevant audit/workflow records.

Capture snapshots, execute representative agent queries, then compare the protected records. Document the comparison method and results. Do not use the application or production database for this acceptance test.

**Status:** Final database-level evidence pending. Passing API/browser tests alone is not proof of database non-mutation.

### Gate 6 — GitHub review and release readiness

**Objective:** Produce an auditable release candidate with reviewed dependencies and deployment controls.

Required activities:

- Review the Governed MQT Quality-Document Retrieval foundation and orchestration pull requests.
- Confirm dependency order and target branches.
- Verify CI against the exact candidate commit.
- Review all migration scripts and configuration changes.
- Confirm no secrets, Entra storage state, or private customer data are committed.
- Update developer documentation and release notes.
- Prepare deployment, backup, recovery, and rollback/forward-fix procedures.
- Obtain technical and business-owner approval before production deployment.

**Status:** Branch synchronization and local test results have been reported. Final PR review, merge approval, and release approval remain pending.

## 4. Why testing completion does not authorize production migration

A green test environment is necessary evidence, but it is not sufficient authorization to change production.

### 4.1 Different data sensitivity and business impact

The test environment uses controlled and synthetic MQT scenarios. Production contains real operational quality records and governed business documentation. Retrieval leakage, incorrect citations, or an incorrect interpretation in production can affect actual investigations and business decisions.

### 4.2 Governance must be proven against lifecycle edge cases

RAG quality depends on document eligibility. Approval, supersession, extraction completion, chunk completeness, embedding availability, and authorization must all be enforced consistently. A successful happy-path test does not prove every lifecycle boundary.

### 4.3 AI output must remain decision support

A fluent answer is not itself authoritative quality evidence. The agent must distinguish sourced facts, missing evidence, and conflicting requirements. Human ownership of quality decisions must remain explicit.

### 4.4 Non-mutation requires direct evidence

Passing endpoint and browser tests does not independently prove that no protected records changed. Database-level before-and-after verification is required to demonstrate the read-only boundary.

### 4.5 Production infrastructure and operations differ

Production readiness includes capacity, performance, pgvector indexing, Gemini quota and latency, outbound network controls, secrets management, monitoring, logging, backup, and recovery. These concerns are not fully established by a successful local or test-environment run.

### 4.6 Migration and rollback are operational changes

A production migration can affect availability and data integrity. It requires reviewed scripts, a tested recovery strategy, an approved deployment sequence, monitoring, ownership, and a rollback or forward-fix plan.

**Therefore:** Do not migrate the production database or deploy Governed MQT Quality-Document Retrieval to production solely because the current test suites pass. Production migration is a separate change requiring its own evidence and approval.

## 5. Recommended release sequence

### Phase A — Finish test-environment acceptance

- Complete Gates 2–5.
- Resolve and document any defects.
- Re-run all suites against the exact release candidate.
- Freeze the candidate and record commit SHAs.

### Phase B — Production readiness review

- Review architecture, security, data governance, and authorization.
- Review migration scripts and database compatibility.
- Validate production secrets, service configuration, Gemini quota, and network access.
- Confirm monitoring, backup, recovery, and rollback/forward-fix procedures.
- Obtain technical and business-owner approval.

### Phase C — Controlled production deployment

Only after explicit approval:

- Follow the organization's approved change window and release process.
- Apply only reviewed and authorized migrations.
- Deploy in the approved sequence.
- Validate service health and access controls.
- Start with a controlled, approved document set.
- Preserve existing human approval and quality-disposition controls.

### Phase D — Production observation

- Monitor latency, errors, availability, and model usage.
- Review retrieval relevance and citation correctness.
- Monitor authorization failures and unexpected access patterns.
- Collect user feedback and investigate defects.
- Release fixes through controlled change management.

## 6. Production approval checklist

Production deployment must remain blocked until all mandatory items have evidence and named approval.

- [ ] Regression suites pass on the release candidate; skipped tests reviewed.
- [ ] Database and pgvector configuration verified.
- [ ] Document approval and version-lifecycle scenarios pass.
- [ ] Active-version retrieval is verified.
- [ ] Organization and facility authorization is verified.
- [ ] Citation correctness is checked against retrieved passages.
- [ ] Missing and conflicting evidence scenarios pass.
- [ ] Database non-mutation is independently verified.
- [ ] AI cannot approve dispositions, release holds, or alter quality records.
- [ ] Production migrations are reviewed and approved.
- [ ] Production backup and recovery are confirmed.
- [ ] Gemini credentials, quota, latency, and service configuration are reviewed.
- [ ] Monitoring, alerting, and operational ownership are defined.
- [ ] Rollback or forward-fix procedures are documented and reviewed.
- [ ] Business owner and technical owner approve the release.

## 7. Final engineering recommendation

Governed MQT Quality-Document Retrieval has reached a strong testing milestone: 668 backend tests passed with 19 skipped, 36 frontend tests passed, 51 Playwright tests passed, and frontend lint/build checks passed in the reported run.

The remaining work is not to add features indiscriminately. It is to close the database-safety, governance, authorization, and release-readiness evidence gaps.

**Decision record:** Continue Governed MQT Quality-Document Retrieval validation in the testing environment. Production database migration and production deployment remain on hold until all mandatory gates are verified, documented, and explicitly approved.

This separation demonstrates disciplined enterprise engineering, responsible AI governance, traceable quality evidence, and controlled production change management.
