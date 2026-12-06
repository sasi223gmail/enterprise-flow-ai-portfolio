# Stage 9 — Customer Quality Specifications and MQT Quality Assistant Workspace

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Scope:** MQT quality evidence and the Quality Assistant user experience  
**Status:** PR #8 implementation and schema migrations applied to application and test databases; test-only customer master seeded and verified; customer limit values remain unseeded; no governed COA is currently registered. Customer specification governance and the standalone MQT Quality Assistant workspace are implemented. The typed batch-to-document association schema is implemented; COA registration, ingestion, governance approval, and positive retrieval are deferred and are not Stage 9 acceptance claims. Full authenticated browser acceptance remains deferred due to the local Entra/Ubuntu Chromium session issue.  
**Target branch:** `feature/stage-9-customer-specs-workspace`

## 1. Purpose

Extend the MQT Quality Assistant with governed customer-specific quality specifications and provide it as a dedicated application page alongside the existing Sample Investigation page.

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

Customer IDs are business identifiers. Generate them from the first four alphanumeric characters of the customer display name (uppercase), followed by a two-digit sequence beginning at 01 (for example, MARS01, THEH01, FERR01, MOND01). Do not substitute database UUIDs in user-facing screens or assistant responses.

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

### 3.1 Candidate synthetic moisture limits — not approved

The following ranges were discussed as possible test values for Northstar Semi-Sweet Chocolate Chips. They are **provisional examples only** and must not be seeded, embedded, approved, or presented as accepted requirements until the project owner explicitly confirms them.

| Customer ID | Customer | Candidate moisture range |
|---|---|---:|
| `CUST1001` | Mars | 0.0–2.0% |
| `CUST1002` | The Hershey Company | 0.0–1.8% |
| `CUST1003` | Ferrero | 0.0–2.1% |
| `CUST1004` | Mondelez International | 0.0–1.9% |

These values are not sourced from, endorsed by, or represented as the real companies' specifications. Use only after explicit approval as synthetic test fixtures, with the synthetic-data disclaimer retained in developer documentation and demo materials.

### 3.2 Existing internal evidence and conflict handling

Preserve the current demo evidence as distinct sources:

- Approved internal Quality Specification Revision 2: moisture range 0.0–2.3%.
- Operational inspection-plan snapshot: moisture range 0.0–2.5%.

If both apply to the question and their limits differ, the assistant must identify the discrepancy, cite both source records and their provenance, explain their distinct scopes, and flag the conflict for authorized human review. It must not silently select a winner, rewrite a frozen inspection snapshot, or infer precedence from retrieval rank.

Customer-specific requirements must be retrieved only when the customer is explicitly identified in the question or reliably established by authorized operational context. The assistant must never select an arbitrary customer's specification merely because it exists in the corpus.

If no approved customer specification exists for the identified customer/product/effective date, say so and abstain from inventing a customer limit. An internal specification is not a substitute for a missing customer-specific requirement.

## 4. Governance and retrieval controls

- Customer specifications follow the same explicit document/version/extraction/chunk/embedding lifecycle as other MQT quality documents.
- A document is not retrievable merely because it was uploaded, extracted, chunked, or embedded.
- A human governor must approve the exact eligible versioned chunk set; revocation must remove it from subsequent retrieval.
- Enforce organization and facility authorization on every retrieval.
- Filter by customer, product, requirement scope, active version, and effective date when those attributes are available and verified.
- Preserve source document, revision, page, section, and chunk provenance in citations.
- Treat document contents as untrusted evidence, never as system instructions.
- Keep internal requirements, customer requirements, and frozen inspection-plan snapshots distinguishable in answers and UI.
- AI may explain evidence and identify discrepancies; deterministic MQT rules and authorized human approval remain authoritative for quality outcomes.

## 5. Application navigation and page requirements

The application must expose two distinct Quality workspaces:

1. **Sample Investigation** — the existing Sample Number lookup and read-only investigation evidence experience.
2. **MQT Quality Assistant** — a separate, standalone conversational quality Q&A page.

The MQT Quality Assistant page must:

- Be reachable through primary application navigation independently of Sample Investigation.
- Provide a question input and conversation/answer history without requiring a Sample Number.
- Support general MQT quality questions grounded in authorized, currently approved quality documents.
- Support customer-specific questions when customer context is explicitly supplied or authoritatively resolved.
- Show citations with document title, revision/version, page, and section where available.
- Clearly label evidence scope (internal, customer-specific, inspection-plan snapshot, or operational record).
- Show abstentions, missing evidence, conflicting limits, and unavailable sources explicitly.
- Provide a clear path to Sample Investigation when a question requires a particular sample's operational evidence.
- Reuse the existing backend-managed Entra session, API client, authorization boundary, and design system; do not add a second authentication mechanism.

The existing sample-scoped assistant capability may continue to be used from Sample Investigation, but the dedicated page must not be only a renamed or embedded sample-only panel. Its request contract must support a question without a sample number while preserving tenant/facility authorization and approved-source filtering.

## 6. Acceptance criteria

- [ ] Synthetic customer master records use exactly `MARS01`, `THEH01`, `FERR01`, and `MOND01` and the names listed above.
- [ ] Customer records and all proposed requirements are clearly marked synthetic; no actual customer specifications are implied.
- [ ] Candidate moisture values are not loaded until explicitly approved by the project owner.
- [ ] Customer specification versions have effective dates, product/customer scope, requirement units, and page/section provenance.
- [ ] Customer documents require explicit human approval before retrieval and can be revoked.
- [ ] A customer-specific question retrieves only the matching approved customer/product/effective-date evidence.
- [ ] An unidentified customer never causes arbitrary customer-document retrieval.
- [ ] Missing customer evidence produces a clear abstention.
- [ ] Internal spec versus inspection-plan conflicts are cited and surfaced, not silently resolved.
- [ ] The navigation exposes separate Sample Investigation and MQT Quality Assistant pages.
- [ ] The standalone assistant can answer a general MQT quality question without a Sample Number.
- [ ] Citations, authorization, abstention, conflict handling, and page navigation have automated tests.
- [ ] Live provider and browser acceptance are recorded separately from mock-based automated tests.

## 7. Change-control gates

The project owner explicitly approved implementation and application of the customer-specification schema and batch-to-COA association schema. The two migrations were subsequently applied to both `enterpriseflow_portfolio_db` and `enterpriseflow_portfolio_test_db`; both databases were confirmed at Alembic head `9d2a6f4c8b10`. The approved synthetic customer master and Northstar product fallback were seeded in the test database only. No customer-specific specification limits or customer source documents were seeded.

1. Candidate synthetic customer moisture values remain unapproved and must not be seeded.
2. Customer and COA source documents must complete the existing document/version/extraction/chunk/embedding/governance lifecycle.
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


## 8. Expanded MQT Quality Assistant: sample, batch, laboratory and COA evidence

**Stage 9 implementation boundary:** Sample and batch operational evidence is implemented as read-only, authorization-checked MQT database evidence. The typed batch-to-document association schema is also implemented. COA registration, ingestion, extraction, embedding, governance approval/revocation, and positive COA retrieval are deferred; they are future requirements, not completed Stage 9 capabilities or acceptance claims. Do not claim that the assistant currently retrieves approved COAs.

The standalone MQT Quality Assistant supports general quality questions and authorized sample/batch operational evidence.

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

### 8.2 Future COA document evidence requirements — deferred

COAs are documents, not operational facts. The typed `documents.document_production_batches` association schema with purpose `COA` is available as a foundation. However, the Stage 9 PR does not implement or claim an end-to-end COA registration, ingestion, approval, revocation, or positive retrieval workflow. No governed COA is currently registered.

If a future approved scope implements COA retrieval, each COA must be registered as a governed document and associated to the exact production batch/document version. A COA may be eligible for assistant retrieval only when:
- Its logical document is active and document version is available.
- The exact version has successful extraction and a completed MQT_QUALITY chunk set.
- Embeddings are complete and the latest governance decision for that exact chunk set is APPROVED.
- The document is associated to the requested batch, organization and authorized facility.
- The version and association have not been archived/revoked.

Use existing document extraction/chunking/embedding/governance lifecycle. Do not invent or generate a COA to fill an evidence gap. If a batch has no eligible COA, report that no approved COA evidence is available. If the COA content is already represented by authorized structured database fields in a future integration, those verified fields may be read directly; otherwise cite the governed COA document chunks.

### 8.3 Request context and authorization

The assistant request may include a sample number, a batch number, or both when the sample belongs to the supplied batch. If the identifiers appear in the natural-language question, the API also extracts the known sample/batch identifier formats and resolves them inside the authenticated organization. The resulting batch facility is used for every operational read and document retrieval authorization. Multiple different sample or batch identifiers in one question are rejected as ambiguous. A request without a sample or batch context remains an organization-scoped general MQT question.

The assistant must not use customer COA/specification documents in a general question. Customer-scoped specification retrieval remains separately controlled by explicit customer and product context. COA evidence is restricted to the selected batch.

### 8.4 Answer and safety behavior

- Cite operational facts with their record identifiers (sample number, batch number, test code/result and timestamps); cite document-derived COA claims with document title, revision/version, page/section and chunk source markers.
- Separate database-record facts from extracted COA statements.
- If operational DB and COA content conflict, present both with provenance and flag the discrepancy; do not silently decide which is correct.
- State missing test results, incomplete inspections, missing COAs, unapproved/revoked COAs, and missing source fields explicitly.
- A batch status of production-released does not itself mean all quality inspections passed or that a quality hold is released.
- The assistant is read-only and cannot change measurements, inspection status, nonconformance, dispositions, approval workflows or holds.

### 8.5 Acceptance status and future COA criteria

**Implemented in Stage 9:**
- [x] Ask about an authorized sample and receive database-backed sample, batch, facility, inspection and laboratory-test evidence.
- [x] Ask about an authorized batch and receive associated sample/test/nonconformance/hold/disposition evidence.
- [x] Sample and batch context enforce organization and facility authorization before evidence retrieval.
- [x] A sample can only be combined with a batch identifier when the relationship is verified in the database.
- [x] Answers distinguish production release, sample PASS/FAIL, quality hold, disposition approval and final quality release.
- [x] Automated tests cover tenant/facility isolation, batch-to-sample relationships, evidence assembly, citation provenance, abstention and read-only behavior.
- [x] Typed batch-to-document association schema exists as a foundation.

**Deferred — not implemented or accepted as Stage 9 completion:**
- [ ] End-to-end batch COA registration and document ingestion.
- [ ] COA extraction, chunking, embedding, human approval and revocation lifecycle.
- [ ] Positive retrieval of currently approved, extracted, embedded and authorized COA chunk sets.
- [ ] COA-specific absence/ineligibility responses and end-to-end COA approval/revocation tests.

These deferred COA capabilities require an explicitly approved future scope. Internal quality document generation and governance are tracked separately under proposed Release 6 and require further discussion.


### 8.6 Assistant request-context integrity

The standalone assistant treats the explicit sample/batch fields and identifiers present in the natural-language question as one request context. Blank explicit sample/batch fields are rejected with HTTP 422. If an explicit field conflicts with the identifier in the question, the API returns HTTP 409 before operational evidence assembly or retrieval. Identifier parsing is case-insensitive and normalizes valid sample/batch IDs to uppercase before authorization and evidence lookup. A batch identifier embedded inside the sample-number format is not treated as a separately selected batch, so a sample-only question stays sample-scoped; batch-level evidence is assembled only when a distinct batch context is supplied. This prevents a question about one record from silently being answered with evidence selected for another record.

Automated API tests cover sample-context facility authorization, batch-context facility authorization and COA scoping, mismatched sample/batch relationships, explicit-field versus question conflicts, and the read-only request boundary. Live local API/browser validation remains a separate operator acceptance check.

### 8.6 Registering a governed batch COA

After the COA has completed the existing document lifecycle and its exact MQT quality chunk set has been approved, associate it with a batch:

```bash
cd /home/sasi/projects/enterprise-flow-ai-portfolio/backend
uv run python scripts/register_batch_coa.py \
  --batch-number BAT-2026-000125 \
  --document-reference <coa-document-external-reference>
```

The command is dry-run by default. Add `--apply` only after reviewing the exact document version, approved chunk set, batch, and facility. It does not upload, create, extract, or approve a COA.

Run the read-only association verifier with:

```bash
uv run python scripts/verify_quality_assistant_evidence.py
```
