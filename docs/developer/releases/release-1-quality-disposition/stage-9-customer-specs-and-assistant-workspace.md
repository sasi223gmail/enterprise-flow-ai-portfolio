# Stage 9 — Customer Quality Specifications and MQT Quality Assistant Workspace

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Scope:** MQT quality evidence and the Quality Assistant user experience  
**Status:** Requirements recorded; synthetic customer limit values and implementation remain subject to approval and validation  
**Target branch:** `feature/stage-9-rag-orchestration`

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

- [ ] Synthetic customer master records use exactly `CUST1001` through `CUST1004` and the names listed above.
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

This document records requirements only. Before implementation:

1. Obtain explicit confirmation of the candidate synthetic customer moisture values, or define other synthetic values.
2. Inspect the existing document/customer/product schema and current Stage 9 branch implementation to determine whether the requirements can be met without a migration.
3. Present any required schema migration and database target for explicit approval before creating or applying it.
4. Keep all seed scripts dry-run by default and restricted to the isolated test database with the existing opt-in protections.
5. Verify exact branch-head tests, live Gemini ingestion/embedding, human governance, authorization, and browser behavior before marking the capability complete.

No database write, migration, seed, approval, or revocation is authorized by this requirements document.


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
