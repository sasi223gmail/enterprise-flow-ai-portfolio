# Quality Team Agent — Requirements, Gaps, and Future Development

**Project:** EnterpriseFlow AI  
**Business domain:** Manufacturing Quality (MQT)  
**Document type:** Living requirements and design discussion record  
**Status:** Proposed requirements; implementation changes require separate approval  
**Last updated:** 2026-12-08

## 1. Purpose and scope

This document captures the Quality Team Agent's current demonstrated capabilities, observed knowledge gaps, proposed business and technical requirements, evaluation criteria, and future development direction.

The immediate scope is the **Quality Team Agent question-and-answer experience**. The current discussion is limited to answering general quality questions and, in later separately scoped tests, questions grounded in sample or batch context. This document does not authorize implementation, database mutation, schema changes, document approval, document revocation, or expansion beyond MQT Quality.

The agent is an evidence assistant. It may explain, retrieve, summarize, identify gaps, and prepare recommendations. It must not independently approve nonconformances, change inspection results, make formal product dispositions, release quality holds, or bypass authorized human decisions.

## 2. Current architecture baseline

The following decisions have already been approved for the Governed MQT Quality-Document Retrieval quality-document retrieval foundation:

| Area | Approved direction |
|---|---|
| Vector storage | PostgreSQL with pgvector |
| Embedding provider | Gemini |
| Embedding model | `gemini-embedding-2` |
| Embedding dimensions | 768 |
| Initial domain scope | MQT Quality only |
| Document governance | Explicit human approval |
| Chunk lifecycle | Versioned |
| Retrieval controls | Tenant-, facility-, and permission-aware |
| AI integration | Provider-neutral gateway with Gemini adapter |

The existing Governed MQT Quality-Document Retrieval architecture and implementation records remain authoritative for detailed technical design. This document adds the Quality Team Agent requirements and evaluation findings; it does not replace the Governed MQT Quality-Document Retrieval quality-document retrieval requirements or implementation guide.

## 3. Current validation baseline

### 3.1 Governed MQT Quality-Document Retrieval synthetic corpus

The isolated test database was seeded and the Governed MQT Quality-Document Retrieval verifier passed all 10 checks. The verified synthetic corpus contains:

- 7 logical documents and 8 document versions.
- 8 embedded chunk sets.
- Miami, Atlanta, and Chicago facility-scoped coverage.
- Organization-wide document coverage.
- A versioned product specification.
- Existing governance decision history preserved.

Newly created chunk sets remain unapproved pending the existing human governance process. Successful embedding or retrieval infrastructure validation does not imply document approval.

### 3.2 Quality Team Agent Q&A tests

**Test 1 — General chocolate quality checks**

Question:  
"What are the key quality checks that should be performed during chocolate manufacturing, and how should a Quality Team investigate and handle an out-of-specification result?"

Observed response:
- Returned a source-grounded answer.
- Identified moisture, particle size, viscosity, and color value as finished-product acceptance checks present in the supplied specification.
- Cited the Northstar Dark Chocolate 70% synthetic quality specification.
- Stated that results outside the documented synthetic ranges require a documented quality nonconformance and human review.
- Explicitly acknowledged that broader process checks and investigation procedures were not present in the supplied sources.

Assessment: General Q&A, specification retrieval, citation output, and evidence-boundary behavior were demonstrated. The response did not establish that the corpus covers the full chocolate manufacturing quality lifecycle.

**Test 2 — Viscosity out-of-specification investigation**

Question:  
"A finished chocolate product fails its viscosity specification. Based on the approved quality documents, explain the investigation steps, evidence required, root-cause analysis, corrective actions, and conditions for product release."

Observed response:
- Retrieved the Northstar Dark Chocolate 70% specification.
- Identified the synthetic viscosity range as 1,200–1,800 cP inclusive.
- Repeated the documented requirement for a quality nonconformance and human review when results fall outside that range.
- Stated that investigation steps, evidence requirements, root-cause analysis, corrective actions, and release conditions were not contained in the supplied sources.
- Asked whether additional operational evidence or document sources should be reviewed.

Assessment: Specification retrieval and evidence-boundary behavior were demonstrated. Detailed investigation-procedure coverage was not demonstrated. This result points first to a knowledge-source coverage gap; it does not by itself prove a retrieval or orchestration defect.

### 3.3 Current capability assessment

| Capability | Current assessment |
|---|---|
| General question submission without sample context | Demonstrated |
| Retrieve supplied quality specification | Demonstrated |
| Identify documented finished-product limits | Demonstrated for tested specification |
| Source attribution | Demonstrated; citation depth should be evaluated further |
| Abstain when requested details are unsupported | Demonstrated |
| Full manufacturing quality-process coverage | Not demonstrated |
| Detailed OOS investigation procedure | Not demonstrated |
| Root-cause and CAPA guidance | Not demonstrated |
| Product hold and release procedure retrieval | Not demonstrated |
| General operational data retrieval without context | Not yet validated by these two tests |
| Sample- or batch-scoped operational evidence | Separate test track; not established by these general Q&A tests |

Do not infer that a capability is implemented or defective solely because it was not exercised by these two questions.

### 3.4 Quality Team Agent Q&A evaluation — 9 completed tests

The following results were supplied by the project owner from the Quality Team Agent. These are functional conversation tests, not a complete retrieval-governance audit or a substitute for automated regression tests.

| Test | Focus | Observed result | Assessment |
|---|---|---|---|
| 1 | General chocolate quality checks and OOS handling | Retrieved finished-product criteria and stated that broader process checks/investigation procedures were not in the supplied sources | Partial; evidence boundaries demonstrated, procedure coverage not demonstrated |
| 2 | Viscosity OOS investigation | Retrieved the documented range (1,200–1,800 cP) and abstained on investigation steps, evidence, root cause, CAPA, and release conditions | Partial; correct limitation, procedure coverage not demonstrated |
| 3 | NS-CHIPS document inventory | Retrieved the NS-CHIPS specification and distinguished the unrelated NS-DARK-70 specification; test methods, manufacturing instructions, and COA were not demonstrated | Partial; document-type coverage incomplete |
| 4 | COA availability | Did not retrieve the COA and correctly stated that available evidence could not distinguish repository absence from inaccessibility | Expected abstention; subsequent read-only governance evidence showed no approval decision |
| 5 | Latest NS-CHIPS specification | Returned Revision 2, moisture 0.0–2.3%, particle size 15–35 µm, and viscosity 1,200–1,800 cP, with a source citation | Functional retrieval pass; approval state was not independently audited by this Q&A response |
| 6 | Miami facility scope | Returned organization-wide requirements and did not invent Miami-specific requirements | Evidence-boundary pass; does not prove facility isolation |
| 7 | Organization-wide vs. Miami-specific requirements | Distinguished organization-wide specification from the absence of retrievable Miami-specific requirements | Evidence-boundary pass; does not prove facility isolation |
| 8 | NS-CHIPS quality test methods | Did not return a method document; an identifier-form query was misinterpreted as operational sample/batch context, and a document-type query still returned only specifications | Retrieval not demonstrated; governance eligibility remains unknown |
| 9 | NS-CHIPS manufacturing/injection instructions | Did not return a manufacturing/injection document and abstained without inventing process steps | Retrieval not demonstrated; governance eligibility remains unknown |

**Overall result:** 9 Q&A tests completed. Tests 5–7 passed their stated functional/evidence-boundary objectives, with the facility-isolation qualification above. Tests 1–3 were partial, Test 4 was an expected abstention, and Tests 8–9 did not demonstrate retrieval of the requested document types.

#### COA governance diagnostic

A read-only database result for `NS-CHIPS-COA-001` showed: document `ACTIVE`; version 1 `AVAILABLE`; extraction `SUCCEEDED`; chunk set `CHUNKED`; embedding `EMBEDDED` at 768 dimensions; one chunk; and no governance decision sequence or latest decision. It also showed zero active batch links.

This supports the conclusion that the COA was technically processed but had no recorded approval decision and was therefore not eligible for governed retrieval under the current approval-aware retrieval rules. The absence of batch links is a Release 6 COA lifecycle concern, not a defect in the current Release 1 retrieval capability.

#### Method and manufacturing-document diagnostic status

The synthetic corpus seed inventory identifies `NS-CHIPS-METHOD-001` and `NS-CHIPS-INJECTION-001`. Their existence in seed definitions does not establish current approval or retrieval eligibility. Their current document/version/extraction/chunk/embedding/latest-governance state has **not** yet been verified. Do not classify their non-retrieval as a confirmed code defect until eligibility is established.

## 4. Business knowledge gaps

The current synthetic sources do not yet demonstrate comprehensive coverage of the following topics. These are proposed document-corpus requirements, not claims that every topic is absent from the wider application.

### 4.1 Manufacturing and product quality controls

Potential governed knowledge sources should cover, where applicable to the product and facility:

- Incoming raw-material inspection and supplier requirements.
- Supplier Certificates of Analysis (COAs).
- In-process quality controls and process parameter limits.
- Finished-product acceptance criteria.
- Laboratory test methods and sampling plans.
- Packaging integrity, labeling, and coding checks.
- Storage, handling, and shelf-life requirements.
- Calibration and measurement-system requirements.
- Cleaning, sanitation, allergen, and foreign-material controls.
- Applicable quality management procedures.

The actual scope and terminology must be confirmed against approved business procedures and applicable regulatory/customer requirements. Synthetic examples must be clearly identified as synthetic.

### 4.2 Out-of-specification and nonconformance investigation

A future approved procedure should define, rather than leave the model to invent:

1. Initial identification and recording of the out-of-specification (OOS) result.
2. Verification of the applicable product/customer specification, revision, facility, and effective date.
3. Review of test method, instrument status, calibration, analyst, and measurement validity.
4. Review of sample collection, preparation, handling, and chain of custody where applicable.
5. Review of production batch history, process parameters, and relevant deviations.
6. Review of raw materials, supplier evidence, and COAs where applicable.
7. Assessment of related samples, batches, prior deviations, and historical trends.
8. Root-cause investigation using the organization's approved methods.
9. Corrective and preventive action (CAPA) planning and effectiveness verification.
10. Documented human review and authorized disposition.

The procedure must specify whether and under what conditions retesting, resampling, rework, or other actions are allowed. The agent must not invent retest rules or recommend repeated testing merely to obtain a passing result.

### 4.3 Evidence requirements

Potential evidence sources include:

- Laboratory results and inspection records.
- Applicable internal and customer specifications.
- Approved test methods and sampling plans.
- COAs and supplier quality records.
- Production batch and process records.
- Equipment, instrument, and calibration records.
- Material genealogy and lot traceability.
- Deviations, nonconformances, and prior CAPAs.
- Environmental, sanitation, and storage records where relevant.
- Review and approval records.

The agent should identify evidence that is present, missing, stale, conflicting, or outside the user's authorization. It must not imply that missing evidence exists.

### 4.4 Product hold, disposition, and release

Future governed procedures should define the organization's authorized process for:

- Placing and maintaining product on hold.
- Reinspection or retesting where permitted.
- Rework or reprocessing.
- Scrap or rejection.
- Return to supplier.
- Any conditional or concession-based release, if the organization permits it.
- Final release authorization and required records.
- Communication and traceability for affected product.

The AI agent may explain the applicable procedure and prepare evidence-based recommendations. Formal disposition and release remain controlled application workflows requiring authorized human action.

## 5. Proposed functional requirements backlog

Priorities below are proposed planning labels and are not implementation commitments.

| ID | Requirement | Priority | Notes |
|---|---|---:|---|
| QTA-001 | General quality question answering | P0 | Demonstrated in initial Q&A tests |
| QTA-002 | Source citations and provenance | P0 | Improve page, section, version, and chunk traceability |
| QTA-003 | Applicable product specification retrieval | P0 | Include customer, product, facility, and effective-date resolution |
| QTA-004 | Document version awareness | P0 | Use governed applicable versions |
| QTA-005 | Tenant-, facility-, and permission-aware retrieval | P0 | Preserve existing security boundaries |
| QTA-006 | Insufficient-evidence behavior | P0 | Demonstrated; expand evaluation |
| QTA-007 | Structured sample and batch context | P1 | Separate scoped Q&A validation |
| QTA-008 | Approved investigation-procedure retrieval | P1 | Requires governed procedure content |
| QTA-009 | Evidence-gap identification | P1 | Distinguish missing from inaccessible evidence |
| QTA-010 | Root-cause analysis assistance | P1 | Must separate facts, hypotheses, and conclusions |
| QTA-011 | CAPA guidance | P1 | Based on approved procedure and human review |
| QTA-012 | Historical quality trend analysis | P2 | Requires defined metrics and authorized data |
| QTA-013 | Cross-batch quality comparison | P2 | Requires scope-aware structured retrieval |
| QTA-014 | Investigation report preparation | P2 | Draft output, not automatically an official record |
| QTA-015 | Audit-ready investigation summaries | P2 | Requires provenance and audit requirements |

Priority definitions: P0 = foundation, P1 = core investigation assistance, P2 = advanced analytics and productivity.

## 6. AI response and safety requirements

The agent should:

1. Answer only within its authorized MQT Quality scope.
2. Prefer approved, applicable, effective document versions.
3. Respect organization, facility, and user permissions at retrieval time.
4. Use structured operational evidence when the question requires sample- or batch-specific facts.
5. Cite evidence for material factual claims.
6. Distinguish documented requirements from AI-generated interpretation or suggestions.
7. Identify missing, conflicting, stale, or inaccessible evidence.
8. Avoid fabricating specifications, procedures, measurements, root causes, or approvals.
9. State uncertainty and abstain when evidence is insufficient.
10. Never change quality records or perform formal approval/release actions.

### 6.1 Proposed answer classifications

The following classifications are candidates for future contract review, not a statement of the current API contract:

- **ANSWERED:** Sufficient authorized evidence supports the response.
- **INSUFFICIENT_EVIDENCE:** Evidence is missing or inadequate.
- **CONFLICTING_EVIDENCE:** Applicable sources disagree and the conflict cannot be safely resolved.
- **CONTEXT_REQUIRED:** A specific product, customer, sample, or batch context is necessary.
- **ACCESS_DENIED:** The user is not authorized to access the requested information.

Review these against existing response schemas and frontend behavior before proposing API changes. Avoid introducing duplicate status concepts where an existing contract already provides equivalent behavior.

### 6.2 Response structure

For investigation-oriented answers, consider a consistent structure:

- Direct answer and scope.
- Applicable requirements and source references.
- Confirmed operational facts, if any.
- Evidence reviewed.
- Missing or conflicting evidence.
- Procedure-supported next steps.
- Human decision or approval required.
- Explicit limitations.

This is a proposed presentation standard and should be evaluated with the current UI before implementation.

## 7. Document governance requirements

Future quality knowledge content should retain the established governed lifecycle:

- Document identity, classification, owner, and source.
- Organization and facility applicability.
- Version and revision history.
- Effective date and superseding relationship.
- Extraction and processing state.
- Versioned chunk and embedding lifecycle.
- Explicit human approval of the exact content eligible for retrieval.
- Revocation and archival controls.
- Audit history and source provenance.

Embedding completion must not make a document eligible for retrieval by itself. A newer version must not silently become effective. Retrieval must apply approval, applicability, version, effective-date, and authorization rules.

## 8. Technical requirements for future design

### 8.1 Retrieval quality

Evaluate the need for:

- Hybrid semantic and keyword retrieval.
- Metadata filters for product, customer, facility, document type, and effective date.
- Version-aware source selection.
- Relevance and evidence-sufficiency thresholds.
- Duplicate, stale, and conflicting source handling.
- Citation-to-chunk and citation-to-page traceability.
- Retrieval diagnostics that can be reviewed without exposing unauthorized content.

### 8.2 Structured operational data

Potential authorized sources include:

- Sample inspection results and measurements.
- Batch production records.
- Product and customer specifications.
- Test acceptance criteria.
- Nonconformance and quality-hold records.
- COA and laboratory evidence.
- Disposition and approval history.

The agent must use authorized application/service boundaries. It must not receive unrestricted database access or bypass existing permission checks.

### 8.3 Security, audit, and reliability

Future design and verification should cover:

- Tenant and facility isolation.
- Permission checks at retrieval time and on every relevant data source.
- Audit logging of questions, evidence references, and consequential actions.
- Prompt-injection resistance for retrieved document content.
- Sensitive-data minimization.
- Citation correctness and unsupported-claim detection.
- Model, prompt, and retrieval configuration version tracking.
- Provider timeout, retry, and failure behavior.
- Repeatable evaluation datasets and regression tests.

## 9. Proposed development roadmap

### Phase A — Foundation validation

- Continue general Quality Team Agent Q&A tests.
- Validate specification retrieval and source citations.
- Validate insufficient-evidence and conflicting-evidence behavior.
- Validate tenant, facility, and permission boundaries.
- Separate general Q&A results from sample/batch-scoped results.

### Phase B — Quality knowledge expansion

- Design a synthetic Quality Investigation Procedure.
- Include OOS, nonconformance, evidence collection, root cause, CAPA, hold, disposition, and release controls.
- Identify document owner, scope, version, effective date, and approval requirements.
- Define test questions and expected source references.
- Submit the document and corpus changes for explicit approval before seeding or approval actions.

### Phase C — Operational evidence integration

- Validate sample and batch data retrieval through authorized services.
- Retrieve measurements and applicable acceptance criteria.
- Identify failed tests and missing evidence.
- Generate evidence-grounded investigation summaries.
- Test facility and tenant boundaries.

### Phase D — Investigation assistance

- Provide procedure-backed investigation checklists.
- Assist with root-cause analysis while labeling hypotheses.
- Provide CAPA guidance from approved procedures.
- Prepare draft investigation summaries.
- Preserve human decision authority and formal workflow controls.

### Phase E — Advanced quality intelligence

- Historical quality trend analysis.
- Repeat nonconformance identification.
- Cross-batch comparisons.
- Quality performance summaries.
- Proactive insights, subject to business approval and validated data quality.

## 10. Proposed acceptance criteria

The Quality Team Agent should not be considered ready for broader operational use solely because document retrieval succeeds.

Proposed acceptance criteria:

1. Retrieves the correct applicable approved specification.
2. Identifies source version, effective date, and applicability.
3. Provides accurate, traceable citations.
4. Respects organization and facility authorization.
5. Excludes unapproved or revoked evidence from authoritative retrieval.
6. Identifies missing operational evidence without implying it exists.
7. Distinguishes an out-of-specification result from a procedural nonconformance.
8. Provides investigation guidance only when supported by approved procedures.
9. Separates facts, hypotheses, and recommendations.
10. Does not invent root causes, test limits, CAPA, or release conditions.
11. Does not approve dispositions or release product.
12. Produces consistent results on a repeatable evaluation set.
13. Records sufficient model and evidence metadata for audit and troubleshooting.

## 11. Evaluation framework

Create a repeatable evaluation set of approximately 30–50 questions before treating broader Q&A as validated. The exact size and pass thresholds remain to be agreed.

Include:
- General quality knowledge questions.
- Product specification and acceptance-limit questions.
- OOS investigation questions.
- Questions answerable from approved procedures.
- Questions deliberately unsupported by the corpus.
- Conflicting-version and effective-date scenarios.
- Sample- and batch-scoped operational questions.
- Missing-COA and missing-evidence scenarios.
- Cross-facility and unauthorized-access scenarios.
- Prompt-injection attempts embedded in retrieved content.

Measure:
- Retrieval relevance and recall.
- Citation correctness and completeness.
- Answer correctness against expected evidence.
- Unsupported-claim rate.
- Correct abstention rate.
- Permission-boundary enforcement.
- Consistency across repeated runs.
- Latency and provider failure behavior.

Define numeric acceptance thresholds only after establishing a baseline and reviewing business risk.

## 12. Open design questions

1. Should the agent support manufacturing categories beyond chocolate after MQT Quality is validated?
2. Which quality procedures are enterprise-wide versus facility-specific?
3. How should conflicting customer and internal specifications be resolved and explained?
4. How are effective dates and superseding versions governed?
5. Should controlled document uploads be supported in a later workstream?
6. Should investigation summaries remain drafts or be saved as formal quality records?
7. Which root-cause methods are approved for the business?
8. Which roles may approve CAPA, disposition, and product release?
9. What evidence is mandatory before release for each product/process category?
10. What quantitative evaluation threshold is required before broader operational use?

## 13. Current development boundaries

Unless separately approved:

- Do not change document approval or revocation state.
- Do not introduce automatic product release or disposition.
- Do not weaken tenant, facility, or permission controls.
- Do not expand beyond MQT Quality.
- Do not perform database mutations or migrations.
- Do not change the approved pgvector/Gemini architecture.
- Do not add or approve corpus content merely to make a test answer more complete.
- Do not treat proposed priorities or roadmap phases as implementation authorization.

## 14. Current outstanding work and delivery checklist

The checklist below is the active planning view for the Quality Team Agent and governed MQT quality-document retrieval capability. Items are not implementation authorization.

### P0 — Resolve current retrieval findings

- [ ] Perform read-only eligibility review for `NS-CHIPS-METHOD-001`: document status, latest available version, extraction status, chunk-set status, embedding status/dimensions, and latest governance decision.
- [ ] Perform the same read-only eligibility review for `NS-CHIPS-INJECTION-001`.
- [ ] If either document is approved and otherwise eligible, trace the retrieval path (scope, product metadata, facility applicability, version selection, authorization filters, ranking, and citation assembly) to identify why it is not returned.
- [ ] Record whether each outcome is an expected governance exclusion, ingestion/processing gap, metadata/filter mismatch, retrieval/ranking issue, or confirmed defect.
- [ ] Preserve all governance decisions. Do not approve, revoke, re-embed, re-chunk, seed, or mutate documents merely to make a Q&A test pass.

### P0 — Specification requirement resolution and structured criteria

- [ ] Define and implement deterministic, per-measurement specification resolution using this precedence: **customer-specific approved requirement → product-specific approved requirement → Northstar default approved requirement**. A more specific source overrides only the measurements it explicitly defines; unresolved measurements continue to the next applicable level.
- [ ] Apply resolution only to requirements that are approved, effective for the relevant date, and applicable to the organization, customer, product, and facility. Preserve tenant/facility authorization boundaries.
- [ ] Verify the existing specification and requirement models, uniqueness constraints, scope semantics, and resolver behavior before changing code or data. Confirm how customer-specific specifications are associated with both customer and product.
- [ ] Perform read-only inspection of approved customer-specific, product-specific, and Northstar-default requirement records, including the source document, revision, effective dates, units, and governance decision. In particular, verify whether the Northstar default defines an approved `COLOR_VALUE` criterion before using it as fallback.
- [ ] Add structured requirement records for the three NS-CHIPS Revision 2 criteria (moisture, particle size, and viscosity) only after validating the target specification identity, source lineage, and any customer-specific overrides. Do not create a `COLOR_VALUE` limit from the sample result or inspection plan.
- [ ] Add automated tests for customer-over-product precedence, product-over-default fallback, per-measurement fallback when a higher-priority source omits a criterion, effective-date/version selection, conflicting or duplicate applicable requirements, and insufficient-evidence behavior.
- [ ] Return requirement-level provenance in assistant evidence: selected specification identity/revision, source scope (customer/product/Northstar default), effective date, measurement code, unit, and source citation. Clearly label synthetic Stage 9 test values as synthetic and not production/customer standards.
- [ ] Keep this as current roadmap enhancement work; Stage 9 and Stage 10 remain closed. No stage reopening, database write, document governance action, or migration is authorized by this checklist.

### P1 — Complete validation evidence
- [ ] Resolve the verified UI/API customer-context mismatch: the standalone workspace permits a customer selection without a product code, but `POST /api/v1/quality/assistant` requires `customer_code` and `product_code` together. Decide whether the UI should require a product before submission or whether the API contract should change; implement and add regression coverage before describing this path as fully supported.

- [ ] Verify organization, facility, and permission isolation with authorized positive and negative test cases. Existing Miami Q&A results are evidence-boundary checks, not proof of isolation.
- [ ] Validate citation correctness and completeness, including document identity, revision, page/section, and traceability to the retrieved passage.
- [ ] Repeat selected questions with paraphrased wording and compare source selection, answer facts, and abstention behavior.
- [ ] Test insufficient, conflicting, superseded, unapproved, revoked, and inaccessible evidence scenarios.
- [ ] Test Gemini timeout/provider failure and confirm safe, non-fabricated failure behavior.
- [ ] Build the proposed 30–50 question evaluation set with expected sources, expected facts, and expected abstentions; agree numeric pass thresholds after a baseline.
- [ ] Complete full authenticated browser/operator acceptance when the local Entra/Ubuntu Chromium session issue is resolved.
- [ ] Complete Release 1 live operator acceptance, deployment readiness, operational observability, and end-to-end demonstration evidence.

### P2 — Future quality knowledge and product capability

- [ ] Design a synthetic, versioned Quality Investigation Procedure covering OOS, nonconformance, evidence collection, root cause, CAPA, hold, disposition, and release; obtain explicit review/approval before corpus changes.
- [ ] Expand governed MQT knowledge coverage only after document ownership, facility scope, effective dates, and approval requirements are agreed.
- [ ] Evaluate sample/batch-scoped operational evidence as a separate test track from general Q&A.
- [ ] Reassess advanced analytics and investigation-report preparation only after the foundation evaluation criteria are met.

### Release 6 boundary — deferred document lifecycle

- [ ] Keep COA registration, generation, batch association, approval/revocation lifecycle, audit history, and complete positive COA retrieval in Release 6.
- [ ] Keep internal quality-document source registration, source-system integration, document generation, governance workspace, and full document lifecycle in Release 6.
- [ ] Do not treat the current COA's zero batch links or missing approval decision as Release 1 implementation defects.

### Change-control rules

- No database mutation, migration, document approval/revocation, or implementation change is authorized by this checklist.
- Keep the existing pgvector/Gemini direction and MQT Quality scope unless separately approved.
- Preserve tenant, facility, and permission boundaries.
- Report historical test counts only with their associated commit and execution context; rerun checks before making current verification claims.

## 15. Recommended next milestone

The immediate next milestone is the **read-only eligibility review** for `NS-CHIPS-METHOD-001` and `NS-CHIPS-INJECTION-001`, followed by retrieval-path diagnosis only if either document is approved and otherwise eligible. Do not mutate document or governance state during this review.

After the retrieval findings are classified and the foundation validation is complete, the next knowledge-expansion milestone may be **Phase B — Quality Knowledge Expansion**: prepare a synthetic, versioned Quality Investigation Procedure covering OOS, nonconformance, evidence requirements, root-cause analysis, CAPA, product hold, disposition, and release. Define expected test questions and source references. Review the document and governance plan before requesting explicit approval for corpus changes.

Maintain a separate implementation decision log so future discussions distinguish:

- Proposed requirements.
- Approved decisions.
- Implemented functionality.
- Verified results.
- Deferred or rejected items.

---

**Document classification:** Engineering requirements and future design reference  
**Status:** Living document; proposals pending review and approval  
**Change history:** 2026-12-08 — Added current-roadmap work for customer/product/Northstar-default specification resolution and structured acceptance criteria; Stage 9 and Stage 10 remain closed. 2026-12-07 — Initial baseline and requirements roadmap recorded; expanded with nine Quality Team Agent Q&A results, COA governance diagnostic, and active outstanding-work checklist.
