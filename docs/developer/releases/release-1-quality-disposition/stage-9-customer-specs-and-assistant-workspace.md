# Governed MQT Quality-Document Retrieval — Customer Quality Specifications and Quality Team Agent Workspace

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Scope:** MQT quality evidence and the Quality Team Agent user experience  
**Status:** Governed MQT Quality-Document Retrieval implementation scope complete. Customer specification governance and the standalone Quality Team Agent workspace are implemented; schema migrations are applied to application and test databases; synthetic customer master data is seeded in the test database only; customer limit values remain unseeded; no governed COA is registered. The typed batch-to-document association schema is a foundation only; COA registration, ingestion, governance approval, and positive retrieval are deferred to Release 6. Full authenticated browser acceptance is explicitly deferred by project-owner decision and is non-blocking for Governed MQT Quality-Document Retrieval completion.  
**Target branch:** `feature/stage-9-customer-specs-workspace`

## 1. Purpose

Extend the Quality Team Agent with governed customer-specific quality specifications and provide it as a dedicated application page alongside the existing Sample Investigation page.

This document records the business requirements. It does not authorize database mutations, migrations, production/customer data ingestion, or treating proposed synthetic values as real customer specifications.

## 2. Synthetic customer master data

Use the following stable customer identifiers and recognizable chocolate-industry customer names in the synthetic demonstration dataset:

| Customer ID | Display name |
|---|---|
| `MARS01` | Mars |
| `THEH01` | The Hershey Company |
| `FERR01` | Ferrero |
| `MOND01` | Mondelez International |

**Demo-data disclaimer:** These are synthetic customer master records for portfolio demonstration only. Their presence does not imply that Northstar Chocolate Manufacturing Group has a commercial relationship, approved specification, contract, or customer endorsement from any named company. Do not use actual customer documents, confidential requirements, logos, or claims of customer approval.

Customer IDs are business identifiers. Generate them from the first four alphanumeric characters of the customer display name (uppercase), followed by a two-digit sequence beginning at 01 (for example, MARS01, THEH01, FERR01, MOND01). Do not substitute database UUIDs in user-facing screens or agent responses.

## 3. Customer-specific specification requirements

Each synthetic customer specification must be a separately identifiable, versioned quality source. At minimum, capture:

- Customer ID and display name.
- Product identity/code and the applicable product/customer mapping.
- Specification document number/title, revision, status, and effective dates.
- Requirement code/name, numeric minimum/maximum, unit, and test method where applicable.
- Source provenance: document version, page, section, and chunk.
- Organization/facility scope and lifecycle state.
- Human governance decision for the exact versioned chunk set.

Customer requirements must be classified as `CUSTOMER`, not `INTERNAL`. They must not be merged into or overwrite the internal product specification or the inspection-plan snapshot.

### 3.1 Parked customer source content — moved to Release 6

The customer-specification framework and deterministic resolver are part of Governed MQT Quality-Document Retrieval. However, customer source-document onboarding, loading customer-specific requirement values, and validating customer/product/effective-date behavior against approved customer content are parked requirements and have been moved to [Release 6](../release-6-internal-quality-document-generation-governance/README.md).

No customer-specific requirement limits or customer source documents are loaded. Candidate synthetic moisture ranges discussed during design are unapproved and must not be seeded, embedded, approved, or presented as accepted requirements. Any future synthetic values must be explicitly approved and clearly labeled as synthetic; they must not be represented as the real companies' specifications.

### 3.2 Existing internal evidence and conflict handling

Preserve the current demo evidence as distinct sources:

- Approved internal Quality Specification Revision 2: moisture range 0.0–2.3%.
- Operational inspection-plan snapshot: moisture range 0.0–2.5%.

If both apply to the question and their limits differ, the agent must identify the discrepancy, cite both source records and their provenance, explain their distinct scopes, and flag the conflict for authorized human review. It must not silently select a winner, rewrite a frozen inspection snapshot, or infer precedence from retrieval rank.

Customer-specific requirements must be retrieved only when the customer is explicitly identified in the question or reliably established by authorized operational context. The agent must never select an arbitrary customer's specification merely because it exists in the corpus.

If no approved customer specification exists for the identified customer/product/effective date, say so and abstain from inventing a customer limit. An internal specification is not a substitute for a missing customer-specific requirement.

## 4. Governance and retrieval controls

- The Governed MQT Quality-Document Retrieval customer-specification framework retains explicit customer/product/effective-date scope, source provenance, and resolver precedence.
- Existing governed MQT RAG retrieval continues to enforce organization/facility authorization, approved chunk-set eligibility, version lifecycle, and source provenance.
- Customer-specific source-document onboarding, customer requirement-content validation, and end-to-end live Gemini ingestion/governance acceptance are parked in Release 6.
- Document contents remain untrusted evidence, never system instructions.
- Internal requirements, customer requirements, and frozen inspection-plan snapshots remain distinguishable.
- AI may explain evidence and identify discrepancies; deterministic MQT rules and authorized human approval remain authoritative for quality outcomes.

## 5. Application navigation and page requirements

The application must expose two distinct Quality workspaces:

1. **Sample Investigation** — the existing Sample Number lookup and read-only investigation evidence experience.
2. **Quality Team Agent** — a separate, standalone conversational quality Q&A page.

The Quality Team Agent page must:

- Be reachable through primary application navigation independently of Sample Investigation.
- Provide a question input and conversation/answer history without requiring a Sample Number.
- Support general MQT quality questions grounded in authorized, currently approved quality documents.
- Support customer-specific questions when customer context is explicitly supplied or authoritatively resolved.
- Show citations with document title, revision/version, page, and section where available.
- Clearly label evidence scope (internal, customer-specific, inspection-plan snapshot, or operational record).
- Show abstentions, missing evidence, conflicting limits, and unavailable sources explicitly.
- Provide a clear path to Sample Investigation when a question requires a particular sample's operational evidence.
- Reuse the existing backend-managed Entra session, API client, authorization boundary, and design system; do not add a second authentication mechanism.

The existing sample-scoped agent capability may continue to be used from Sample Investigation, but the dedicated page must not be only a renamed or embedded sample-only panel. Its request contract must support a question without a sample number while preserving tenant/facility authorization and approved-source filtering.

## 6. Acceptance criteria

- [ ] Synthetic customer master records use exactly `MARS01`, `THEH01`, `FERR01`, and `MOND01` and the names listed above.
- [ ] Customer records and all proposed requirements are clearly marked synthetic; no actual customer specifications are implied.
- [ ] Candidate moisture values are not loaded until explicitly approved by the project owner.
- [x] Customer specification applicability records retain customer/product scope, effective dates, source version, approved chunk-set reference, and provenance.
- [x] Resolver precedence is deterministic across customer/product, customer/global, Northstar/product, and Northstar/global.
- [x] Unscoped retrieval excludes customer-specific specifications; customer-scoped retrieval is restricted to the selected customer and internal sources.
- [x] Missing applicable customer specification does not cause an invented customer requirement.
- [ ] Customer source-document onboarding, approved customer-content ingestion, live effective-date behavior against customer source documents, and full source lifecycle acceptance are deferred to Release 6.- [ ] Internal spec versus inspection-plan conflicts are cited and surfaced, not silently resolved.
- [ ] The navigation exposes separate Sample Investigation and Quality Team Agent pages.
- [ ] The standalone agent can answer a general MQT quality question without a Sample Number.
- [ ] Citations, authorization, abstention, conflict handling, and page navigation have automated tests.
- [ ] Live provider and browser acceptance are recorded separately from mock-based automated tests.

## 7. Change-control gates

The project owner explicitly approved implementation and application of the customer-specification schema and batch-to-COA association schema. The two migrations were subsequently applied to both `enterpriseflow_portfolio_db` and `enterpriseflow_portfolio_test_db`; both databases were confirmed at Alembic head `9d2a6f4c8b10`. The approved synthetic customer master and Northstar product fallback were seeded in the test database only. No customer-specific specification limits or customer source documents were seeded.

1. Candidate synthetic customer moisture values remain unapproved and must not be seeded.
2. Customer source-document onboarding and COA document lifecycle requirements are moved to Release 6; no customer source documents or COAs are included in Governed MQT Quality-Document Retrieval acceptance.
3. Seed and registration scripts remain dry-run by default and restricted to the isolated test database.
4. Preserve the generated initial migration; do not reset, truncate, downgrade, or destructively clean either database.
5. Verify exact branch-head tests, live Gemini ingestion/embedding, human governance, authorization, and browser behavior before marking the capability complete.

Database migrations were applied as recorded above. The test-only customer master seed contains four synthetic customer master records and the Northstar `NS-CHIPS` fallback, with no customer-specific requirement limits. No customer COA has been registered, and no COA approval/revocation or customer-specific specification approval has been performed.


## Customer specification registration

After a customer document has been ingested, extracted, embedded, and explicitly approved for its exact MQT quality chunk set, register its effective applicability with:

```bash
uv run python scripts/register_customer_quality_specification.py \
  --customer-code MARS01 \
  --scope PRODUCT \
  --product-code NS-CHIPS \
  --source-reference <approved-document-external-reference> \
  --specification-number <customer-spec-number> \
  --revision <revision> \
  --effective-from 2026-01-01
```

The command is dry-run by default. Add `--apply` only after reviewing the target, source version, approval, and effective dates. For a customer-wide specification, use `--scope GLOBAL` and omit `--product-code`. The command inserts no requirement limits; it registers the provenance and applicability of an already governed source.


## 8. Expanded Quality Team Agent: sample, batch, laboratory and COA evidence

**Governed MQT Quality-Document Retrieval implementation boundary:** Sample and batch operational evidence is implemented as read-only, authorization-checked MQT database evidence. The typed batch-to-document association schema is also implemented. COA registration, ingestion, extraction, embedding, governance approval/revocation, and positive COA retrieval are deferred; they are future requirements, not completed Governed MQT Quality-Document Retrieval capabilities or acceptance claims. Do not claim that the agent currently retrieves approved COAs.

The standalone Quality Team Agent supports general quality questions and authorized sample/batch operational evidence.

### 8.1 Operational database is authoritative

Read operational facts directly from the existing MQT database models. Do not create duplicate documents or RAG chunks for data already represented in operational tables.

For a sample context, include as applicable:
- Organization and facility identity, sample number, sample sequence, sampled/completed timestamps, and inspection status.
- Parent batch identity, product, batch production/release status, production dates, formula and packaging snapshots.
- Inspection plan and frozen plan snapshot, customer requirement snapshot, and all recorded tests/measurements including test method, measured value, unit, PASS/FAIL result and timestamp.
- Nonconformance number/status/reason/severity/description and failure evidence.
- Quality hold state, placed/released timestamps and reason.
- Disposition proposal, approval outcome, rationale and timestamps; approval workflow status.
- Evidence gaps and unavailable sources.

For a batch context, include the batch/product/facility/production snapshots and every associated sample inspection, test result, nonconformance, hold and disposition. Summaries must distinguish a batch production release from quality disposition/quality release; never conflate those statuses.

### 8.2 COA lifecycle and retrieval — moved to Release 6

The typed `documents.document_production_batches` association schema with purpose `COA` is present as a foundation. COA registration, ingestion, extraction, chunking, embedding, approval/revocation, batch association operations, positive retrieval, and COA-specific abstention behavior are all parked requirements consolidated in [Release 6](../release-6-internal-quality-document-generation-governance/README.md). No governed COA is registered, and Governed MQT Quality-Document Retrieval does not claim COA retrieval.

### 8.3 Request context and authorization

The agent request may include a sample number, a batch number, or both when the sample belongs to the supplied batch. If the identifiers appear in the natural-language question, the API also extracts the known sample/batch identifier formats and resolves them inside the authenticated organization. The resulting batch facility is used for every operational read and document retrieval authorization. Multiple different sample or batch identifiers in one question are rejected as ambiguous. A request without a sample or batch context remains an organization-scoped general MQT question.

The agent must not use customer COA/specification documents in a general question. Customer-scoped specification retrieval remains separately controlled by explicit customer and product context. COA evidence is restricted to the selected batch.

### 8.4 Answer and safety behavior

- Cite operational facts with their record identifiers (sample number, batch number, test code/result and timestamps); cite document-derived COA claims with document title, revision/version, page/section and chunk source markers.
- Separate database-record facts from extracted COA statements.
- If operational DB and COA content conflict, present both with provenance and flag the discrepancy; do not silently decide which is correct.
- State missing test results, incomplete inspections, and missing operational source fields explicitly. COA absence/eligibility behavior is part of the deferred Release 6 scope.
- A batch status of production-released does not itself mean all quality inspections passed or that a quality hold is released.
- The agent is read-only and cannot change measurements, inspection status, nonconformance, dispositions, approval workflows or holds.

### 8.5 Acceptance status and future COA criteria

**Implemented in Governed MQT Quality-Document Retrieval:**
- [x] Ask about an authorized sample and receive database-backed sample, batch, facility, inspection and laboratory-test evidence.
- [x] Ask about an authorized batch and receive associated sample/test/nonconformance/hold/disposition evidence.
- [x] Sample and batch context enforce organization and facility authorization before evidence retrieval.
- [x] A sample can only be combined with a batch identifier when the relationship is verified in the database.
- [x] Answers distinguish production release, sample PASS/FAIL, quality hold, disposition approval and final quality release.
- [x] Automated tests cover tenant/facility isolation, batch-to-sample relationships, evidence assembly, citation provenance, abstention and read-only behavior.
- [x] Typed batch-to-document association schema exists as a foundation.

**Moved to Release 6:** All COA registration, ingestion, extraction, chunking, embedding, human approval/revocation, batch-specific retrieval, absence/ineligibility handling, and COA end-to-end tests are now Release 6 requirements. The Governed MQT Quality-Document Retrieval implementation boundary is limited to the typed batch-document association schema; it does not claim COA lifecycle or retrieval functionality.


### 8.6 agent request-context integrity

The standalone agent treats the explicit sample/batch fields and identifiers present in the natural-language question as one request context. Blank explicit sample/batch fields are rejected with HTTP 422. If an explicit field conflicts with the identifier in the question, the API returns HTTP 409 before operational evidence assembly or retrieval. Identifier parsing is case-insensitive and normalizes valid sample/batch IDs to uppercase before authorization and evidence lookup. A batch identifier embedded inside the sample-number format is not treated as a separately selected batch, so a sample-only question stays sample-scoped; batch-level evidence is assembled only when a distinct batch context is supplied. This prevents a question about one record from silently being answered with evidence selected for another record.

Automated API tests cover sample-context facility authorization, batch-context facility authorization and COA scoping, mismatched sample/batch relationships, explicit-field versus question conflicts, and the read-only request boundary. Live local API/browser validation remains a separate operator acceptance check.

### 8.6 Batch-to-document association foundation

The schema supports a typed batch-to-document association. The future operational registration workflow, COA ingestion/governance, and verification of eligible COA retrieval are Release 6 requirements. Do not treat the presence of the association schema or a dry-run registration script as evidence that a governed COA is available to the agent.

## 9. Governed MQT Quality-Document Retrieval completion statement

The Governed MQT Quality-Document Retrieval implementation scope described in this document is complete. The implemented customer-specification framework, governed MQT RAG foundation/retrieval controls, standalone Quality Team Agent, and read-only sample/batch evidence are not pending implementation work.

The only Governed MQT Quality-Document Retrieval validation deferral is the full authenticated browser acceptance run, which the project owner has explicitly chosen to postpone until the local Entra/Ubuntu Chromium session issue resolves. It is non-blocking for progression to the next planned stage. No other implementation item is carried forward from this Governed MQT Quality-Document Retrieval scope.

All deferred document-lifecycle and governance capabilities are tracked in [Release 6](../release-6-internal-quality-document-generation-governance/README.md), which remains proposed and unapproved for implementation.
