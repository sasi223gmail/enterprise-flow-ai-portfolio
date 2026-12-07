# Release 6 — Internal Quality Document Generation and Governance

**Business team:** Quality  
**Status:** Proposed requirements backlog — requires business and technical discussion  
**Origin:** Consolidated parked requirements from Release 1 / Governed MQT Quality-Document Retrieval  
**Implementation authorization:** Not approved  
**Database/schema changes:** Not approved  
**Delivery dates:** Not committed

## 1. Purpose

Release 6 is the single destination for document-related requirements deliberately parked from Release 1 / Governed MQT Quality-Document Retrieval. It covers the internal quality-document lifecycle end to end: internal source registration, source-system integration and document generation, version/revision control, extraction and processing, versioned chunks and embeddings, human approval/revocation, approved-content retrieval, audit history, and a governance workspace. It also covers the deferred onboarding and lifecycle of approved customer quality sources needed by the Quality Team Agent.

Release 6 is a planning record only. Nothing in this document authorizes implementation, migrations, database mutations, production/customer document ingestion, synthetic requirement seeding, or deployment.

## 2. Proposed business outcomes

- Generate trusted quality documents directly from authoritative MQT operational data.
- Support controlled customer quality-source onboarding where explicitly approved.
- Preserve document identity, version, provenance, governance decisions, and audit history.
- Make only eligible, approved, authorized document content available to RAG and the Quality Team Agent.
- Keep document approval separate from sample inspection, quality disposition approval, and production/batch release.

## 3. Parked requirements consolidated from Governed MQT Quality-Document Retrieval

### 3.1 Customer source-document onboarding and specification content

The Governed MQT Quality-Document Retrieval customer specification model, read-only APIs, resolver, and retrieval isolation are implemented. The following content and lifecycle requirements are parked here:

- Onboard customer quality specification source documents only after explicit source/owner and data-use approval.
- Support document/version registration, extraction, quality-document classification, chunking, Gemini embeddings, and provenance.
- Require human approval of the exact customer document version/chunk set before retrieval; support revocation and ensure revoked/superseded sources are excluded.
- Validate customer/product/global scope, revision, effective dates, requirement units, test methods, and page/section provenance against approved source content.
- Exercise customer/product/effective-date resolver behavior with approved customer source documents and authorized requirement values.
- Keep customer requirements distinct from internal specifications and frozen inspection-plan snapshots; surface conflicts without silently selecting a winner.
- Preserve tenant/facility authorization and ensure general retrieval cannot expose customer-specific sources.
- Keep all demo customer records and any future synthetic requirements explicitly labeled as synthetic; never imply endorsement or actual customer specifications.

**Unapproved candidate examples:** The following moisture ranges were previously discussed as synthetic test candidates only. They are not real customer specifications, are not approved, and must not be loaded or used for acceptance without explicit project-owner approval:

| Synthetic customer label | Candidate moisture range |
|---|---:|
| Mars (synthetic demo identity) | 0.0–2.0% |
| The Hershey Company (synthetic demo identity) | 0.0–1.8% |
| Ferrero (synthetic demo identity) | 0.0–2.1% |
| Mondelez International (synthetic demo identity) | 0.0–1.9% |

These candidate values are retained only as a historical discussion record. They must not be represented as requirements of the named companies.

### 3.2 COA lifecycle and batch association

The typed `documents.document_production_batches` association schema with purpose `COA` exists as a foundation. The following end-to-end capabilities are parked:

- Register a COA document and exact version against the relevant organization, facility, and production batch.
- Complete extraction, MQT_QUALITY classification, chunking, and Gemini embedding.
- Require explicit human approval of the exact versioned chunk set and preserve approval/revocation history.
- Enforce active document/version, completed extraction/chunking/embedding, current approval, batch association, tenant/facility authorization, and non-archived/non-revoked state at retrieval time.
- Retrieve eligible COA evidence only for the selected batch; do not expose customer COAs in general unscoped questions.
- Cite COA claims with document title, revision/version, page, section, and chunk provenance.
- Explicitly report missing, unapproved, revoked, incomplete, or otherwise ineligible COA evidence; never fabricate or generate a COA as a substitute for a missing source.
- Test approval, revocation, supersession, extraction/embedding failures, batch mismatch, tenant/facility isolation, citations, and abstention.

### 3.3 Internal quality-document source registration and generation

Register approved internal quality-document sources and source systems with explicit ownership, business purpose, source type, authoritative system/reference, organization/facility scope, classification, retention rules, and permitted downstream use. The source registry must distinguish source-system records, controlled templates, generated artifacts, and externally supplied documents if a future scope decision permits them.

Source-system integration and generation requirements:

- Integrate with authoritative MQT services/data for approved generation triggers and source facts; do not introduce a second system of record for operational quality data.
- Register source-system identity, source record references, generation trigger/context, template version, and the exact source-data snapshot used for each generated artifact.
- Support controlled, repeatable document generation from approved templates and versioned mappings; record failures and retries without silently creating duplicate or conflicting active documents.
- Register each generated document as a governed document with stable identity, version/revision, provenance, processing state, and lifecycle status.
- Provide a governance workspace for authorized users to inspect source registrations, document versions, extraction/processing status, chunk sets, embedding status, approval/revocation history, retrieval eligibility, and audit events.

Proposed generated document types:

- Certificates of Analysis (COAs).
- Laboratory test reports.
- Quality investigation reports.
- Batch quality release reports.

Proposed controls and capabilities:

- Controlled templates with explicit, versioned mappings to authoritative MQT fields and calculations.
- Generation from verified MQT operational facts, inspection-plan snapshots, approved specifications, and laboratory measurements.
- Source registration, source-system integration, generation triggers, source snapshots, and end-to-end lineage from authoritative record to generated document version.
- Clear distinction between source facts, derived calculations, generated narrative, and missing data.
- Stable document identity, immutable versions, source references, generation context, timestamps, and content-integrity metadata.
- Human review and approval, rejection, supersession, and revocation workflows.
- Append-only audit history for generation, edits/revisions, review decisions, approvals, revocations, and access.
- Private artifact storage with access controls, retention, backup, and recovery requirements.
- Generated-document lifecycle integration with approved RAG retrieval and the Quality Team Agent.

Document approval must not approve a sample, disposition, quality hold release, or production batch. Those remain separate MQT workflows and controls.

## 4. Governance, security, and retrieval principles

- MQT remains the authoritative source for operational quality facts.
- Generated reports must not silently overwrite or reinterpret source records.
- Only approved, active, versioned, successfully processed document content may be retrieved.
- Retrieval must re-evaluate current approval, version, lifecycle, organization, facility, customer, product, and batch scope as applicable.
- Customer-specific sources must remain isolated from general retrieval.
- Revocation and supersession must take effect for subsequent retrieval.
- Document text is untrusted evidence, never system instructions.
- AI may assist with drafting and explanation; authorized humans own document approval and all consequential quality decisions.
- No auto-approval of generated documents or source specifications.

## 5. Storage and operational dependencies

The implementation design must explicitly resolve:

- Private artifact storage and lifecycle/retention policy.
- Malware scanning and fail-closed behavior for any future external upload path.
- Extraction service and supported document formats.
- Gemini embedding configuration, quota, retries, and failure handling.
- Template ownership, versioning, and change control.
- Audit-event retention and artifact integrity verification.
- Backup, recovery, monitoring, and operational support ownership.

No upload capability may be enabled until private storage and a real malware-scanning control are configured and verified. If external uploads are later approved, they must be explicitly scoped; they are not implied by this requirements document.

## 6. Acceptance criteria — to be refined during Release 6 discovery

- [ ] Business owners approve document types, intended users, and generation triggers.
- [ ] Template and MQT source-field mappings are reviewed and version-controlled.
- [ ] Generated reports reconcile to authoritative MQT source records.
- [ ] Document identity, immutable versioning, integrity, and provenance are verified.
- [ ] Human approval, rejection, supersession, revocation, and audit workflows are verified.
- [ ] Private artifact storage, access control, retention, backup, and recovery are approved and tested.
- [ ] Customer source onboarding and effective-date specification resolution are verified against approved source documents.
- [ ] COA batch association, approval lifecycle, positive retrieval, citation, and abstention are verified.
- [ ] Retrieval authorization and customer/batch isolation are tested.
- [ ] Revoked, superseded, incomplete, or unauthorized sources are excluded.
- [ ] AI-generated text is clearly distinguished from verified operational data.
- [ ] Document approval cannot mutate inspection, disposition, hold, or production-release state.
- [ ] Malware scanning and fail-closed upload controls are verified before any external upload path is enabled.
- [ ] Operational monitoring, support, recovery, and release controls are defined.

## 7. Explicit exclusions and decision gates

- This backlog does not authorize implementation or migrations.
- No customer-specific requirement limits are approved by this document.
- No actual customer specification, COA, or confidential source document may be loaded without explicit approval.
- The historical candidate moisture ranges above remain unapproved and must not be used as acceptance fixtures without a separate explicit decision.
- External PDF upload is not assumed. Internal generated artifacts are the initial direction; any external upload capability requires a separate scope decision and security review.
- Release 6 must be discussed and explicitly approved before implementation begins.
- The Release 1 / Governed MQT Quality-Document Retrieval authenticated browser acceptance issue remains a Governed MQT Quality-Document Retrieval validation item; it is not a Release 6 feature requirement.
- Existing Governed MQT Quality-Document Retrieval schema foundations and implemented resolver/retrieval controls do not imply that the deferred Release 6 workflows are implemented.
