# Unified Quality Team Agent Orchestration Architecture

**Release:** 1 — AI-Assisted Manufacturing Quality Disposition  
**Capability:** Unified, read-only Quality Team Agent  
**Domain boundary:** Manufacturing Quality (MQT)  
**Status:** Target architecture and implementation alignment; changes require separate approval  
**Last updated:** 2026-12-07

## 1. Executive summary

EnterpriseFlow AI uses one **Unified Quality Team Agent** as the conversational entry point for manufacturing-quality questions. The agent coordinates authorized application services and governed quality-document retrieval, then produces one evidence-grounded response.

This is a **single-agent orchestration architecture**, not a multi-agent system. Sample investigation, batch context, customer/product specifications, approved quality documents, and other evidence sources are capabilities exposed behind the orchestrator. They are not independent conversational agents.

The architectural objective is:

> One user question → one orchestration flow → the relevant authorized evidence sources → one validated answer with provenance and explicit evidence gaps.

The primary conversational API is:

`POST /api/v1/quality/assistant`

A separate sample-investigation workflow remains available for focused sample investigation and AI summarization. Its existence does not create a second user-facing agent or change the unified architecture.

This document distinguishes:
- **Implemented baseline:** behavior documented in the current repository implementation.
- **Target architecture:** the recommended explicit orchestration structure and controls to evolve toward.
- **Open validation:** behavior that still requires broader tests or runtime acceptance.

It is an architecture/design record, not authorization to modify application code, database schema, migrations, document governance state, or production data.

## 2. Goals and non-goals

### Goals

- Provide one conversational entry point for general MQT questions and supported sample, batch, and customer/product contexts.
- Resolve context and authorization on the server, never trusting tenant, facility, actor, or permission claims supplied by the client.
- Select only evidence sources relevant to the question.
- Reuse existing application services and Governed MQT Quality-Document Retrieval rather than duplicating business logic.
- Keep retrieval and operational evidence read-only.
- Preserve source provenance, document revision, scope, and authorization boundaries.
- Make uncertainty, conflicting evidence, and unavailable evidence explicit.
- Keep consequential quality decisions under authorized human control.

### Non-goals

- Multiple collaborating agents, agent-to-agent delegation, or separate Sample/Batch/Specification/COA agents.
- Direct LLM access to PostgreSQL or unrestricted application internals.
- Model-selected arbitrary tools, SQL generation, or client-supplied tool arguments.
- Autonomous changes to inspection measurements, nonconformance records, disposition decisions, approvals, or quality holds.
- Expanding beyond MQT Quality in this delivery.
- Treating unapproved, superseded, unavailable, or out-of-scope documents as retrievable evidence.

## 3. Architecture at a glance

```mermaid
flowchart TB
    USER[Quality team user] --> UI[Standalone Quality Team Agent workspace]
    UI --> API[POST /api/v1/quality/assistant]
    API --> AUTH[Authenticated principal and server-side scope authorization]
    AUTH --> ORCH[Unified Quality Agent Orchestrator]

    ORCH --> INTENT[Question and context classification]
    INTENT --> PLAN[Evidence plan and source selection]

    PLAN --> OPS[Operational evidence services]
    PLAN --> DOCS[Governed MQT Quality-Document Retrieval]

    OPS --> SAMPLE[Sample investigation service]
    OPS --> BATCH[Batch and associated sample context]
    OPS --> SPEC[Customer/product specification resolver]
    DOCS --> ELIG[Document eligibility and governance filters]
    ELIG --> VEC[(PostgreSQL + pgvector)]
    ELIG --> CHUNKS[Approved, versioned document chunks]

    SAMPLE --> EVID[Normalized evidence envelope]
    BATCH --> EVID
    SPEC --> EVID
    CHUNKS --> EVID

    EVID --> VALIDATE[Evidence validation, provenance and conflict checks]
    VALIDATE --> LLM[Provider-neutral AI gateway]
    LLM --> GEM[Gemini generation adapter]
    GEM --> RESPONSE[One grounded response with citations and gaps]
    RESPONSE --> UI

    AUTH -.-> AUDIT[Authorization and audit records]
    ORCH -.-> AUDIT
    VALIDATE -.-> AUDIT
```

The orchestrator coordinates services inside the existing modular-monolith backend. It does not introduce a distributed agent mesh or a second independent AI runtime.

## 4. Architectural components and responsibilities

| Component | Responsibility | Boundary |
|---|---|---|
| Quality Team Agent workspace | Captures the question and optional sample, batch, customer, and product context; displays one answer | Presentation only; no authorization decisions |
| Unified API | Validates request shape and obtains authenticated principal | Client cannot nominate tenant, facility, or actor |
| Authorization and scope resolver | Resolves organization membership, permitted facility scope, and applicable permissions | Server-side authoritative checks |
| Orchestrator | Classifies intent, builds a bounded evidence plan, invokes relevant providers, and coordinates synthesis | One orchestration flow; no independent agents |
| Operational evidence providers | Return authorized sample, batch, measurement, nonconformance, hold, disposition-history, or specification evidence | Existing application-service boundaries; read-only for the assistant |
| Governed document retrieval | Returns eligible approved quality-document passages and citations | MQT Quality scope, version lifecycle, governance and permission filters |
| Evidence normalizer/validator | Normalizes source metadata, checks provenance and applicability, identifies gaps/conflicts | No unsupported inference or silent source substitution |
| Provider-neutral AI gateway | Sends bounded evidence and instructions to the configured model provider | No database access; provider adapter is replaceable |
| Response validator | Enforces response structure, citation integrity, evidence limitations, and safe abstention | Rejects unsupported citations or unsupported factual claims |
| Audit/telemetry | Records relevant request, authorization, provider, retrieval, and outcome metadata | Avoid sensitive payload and credential logging |

### Design principle: capabilities, not agents

A sample investigation service, a batch evidence service, and a specification resolver are **evidence providers**. They expose bounded application capabilities to the same orchestrator. They do not own independent conversations, system prompts, agent memory, tool-selection loops, or autonomous decision authority.

## 5. Request and orchestration lifecycle

1. **Receive the question.** The workspace submits the natural-language question and optional business context to the unified endpoint.
2. **Authenticate.** The API obtains the principal from the backend-managed authenticated session.
3. **Resolve scope.** The backend derives organization membership and authorized facility scope. Client-supplied tenant/facility/actor identity is not authoritative.
4. **Validate context.** The API validates identifiers and context combinations. Sample and batch relationships are checked server-side. Customer and product identifiers are resolved as a pair where required.
5. **Classify intent.** The orchestrator identifies the likely evidence needs: general quality knowledge, sample investigation, batch context, customer/product specification, or a combination.
6. **Build a bounded evidence plan.** The server chooses from an allow-listed set of provider operations. It does not expose arbitrary tools or unrestricted tool selection to the model.
7. **Retrieve operational evidence.** Only the relevant authorized application services are called. Each provider enforces its own organization/facility boundary.
8. **Retrieve governed document evidence.** When applicable, the retrieval service filters by MQT Quality scope, active document/version state, successful extraction, embedded current chunks, latest approval decision, and retrieval authorization.
9. **Normalize and validate evidence.** The orchestrator records source type, stable identifiers, revision/version, effective/applicability context where available, scope, and citation references. Missing or conflicting evidence is retained as a gap, not silently resolved.
10. **Generate one response.** The provider-neutral AI gateway receives the question and bounded evidence package. The model summarizes evidence; it does not query databases or independently select privileged tools.
11. **Validate the answer.** The response layer checks citation references and ensures the answer does not claim facts unsupported by supplied evidence.
12. **Return and record outcome.** The API returns one structured response. Relevant operational metadata is logged without exposing credentials or unnecessary sensitive source content.

Not every request invokes every provider. The evidence plan should be the smallest set of authorized sources sufficient to answer the question.

## 6. Evidence provider catalogue

The following catalogue defines the intended provider boundaries. It does not assert that every provider has already been implemented as a separate class or that every combination has passed end-to-end acceptance.

| Evidence provider | Example questions | Evidence returned |
|---|---|---|
| General governed quality knowledge | What quality controls apply to this product? | Eligible approved quality-document passages and citations |
| Sample investigation | Why did this sample fail? | Sample identity, inspection context, requirement snapshots, measurements, nonconformance, hold, disposition/approval history, evidence gaps |
| Batch context | What quality issues are associated with this batch? | Authorized batch/product/facility context and associated sample/inspection evidence |
| Customer/product specification | What customer acceptance limits apply? | Deterministically resolved applicable customer/product specification and its approved source evidence |
| Combined operational + document evidence | Does the sample meet the approved specification? | Applicable operational results plus the approved specification revision and citations |

### Source selection examples

| Question pattern | Minimum relevant providers |
|---|---|
| General MQT question with no business identifier | Governed quality-document retrieval, if the question requires documented evidence |
| Specific sample failure | Sample investigation; add governed documents only when standards/methods/specifications are relevant |
| Batch-level quality summary | Batch context and associated sample evidence; add applicable governed documents as needed |
| Customer-specific acceptance criteria | Customer/product specification resolver and its source evidence |
| Compare measured result with an applicable limit | Operational measurement evidence plus the deterministically resolved applicable specification |
| COA availability | Governed retrieval/COA evidence only when an eligible approved COA source exists; otherwise explicitly report that evidence is unavailable |

## 7. Governed document retrieval boundary

The unified orchestrator must call the existing Governed MQT Quality-Document Retrieval capability. It must not implement a parallel vector query path or bypass governance.

The approved retrieval foundation is:

- PostgreSQL with pgvector.
- Gemini embeddings using `gemini-embedding-2`, 768 dimensions.
- MQT Quality-only initial scope.
- Explicit human governance and append-only governance decision history.
- Versioned document and chunk lifecycle.
- Tenant-, facility-, and permission-aware retrieval.
- Provider-neutral AI gateway with a Gemini adapter.

Retrieval eligibility is subject to the authoritative retrieval implementation and must include the applicable checks for:
- non-null chunk embeddings;
- `MQT_QUALITY` chunk-set scope and successfully chunked/embedded state;
- active document status;
- available current document version;
- successful extraction;
- latest governance decision being `APPROVED`;
- the caller's `documents.rag.retrieve` permission and applicable facility scope.

Approval, revocation, ingestion, chunking, embedding, and document lifecycle changes are governance/administrative workflows. The conversational agent cannot perform them.

A document's existence, successful embedding, or presence in vector storage does not by itself make it eligible for retrieval. In particular, no COA should be represented as available merely because a COA record or embedded chunk exists.

## 8. API and workflow boundaries

### Primary unified conversational endpoint

`POST /api/v1/quality/assistant`

This is the primary user-facing conversational endpoint for general MQT questions and optional supported business context. It coordinates authorization, context resolution, relevant operational evidence, governed document retrieval, and one answer.

The request must not allow the client to override authenticated organization, facility, user, or permission scope. Customer and product context must be supplied together where the API contract requires the pair. Sample/batch combinations must pass server-side relationship validation.

### Dedicated sample investigation endpoint

`POST /api/v1/quality/agent/investigations`

This is a constrained sample-specific investigation workflow. The server selects and executes the fixed read-only `get_quality_sample_investigation` tool. The model summarizes the authorized structured JSON result; it does not choose tools or receive tool schemas for selection.

This route is a specialized API workflow, not a separate conversational agent.

### Related routes

| Route | Role in the architecture |
|---|---|
| `GET /api/v1/quality/samples/{sample_number}/investigation` | Deterministic read-only sample investigation retrieval |
| `POST /api/v1/quality/samples/{sample_number}/ai-summary` | Sample-scoped AI summary workflow |
| `POST /api/v1/quality/samples/{sample_number}/assistant` | Legacy sample-scoped document Q&A workflow |
| `GET /api/v1/quality/customers` | Customer selection support |
| `GET /api/v1/quality/customers/{customer_code}/products/{product_code}/specification` | Customer/product specification resolution |

These supporting routes do not replace the unified conversational endpoint.

## 9. Evidence contract and response behavior

The orchestrator should pass evidence to synthesis in a normalized, typed envelope. The exact implementation schema may evolve, but each evidence item should carry as much of the following metadata as the source supports:

| Field | Purpose |
|---|---|
| `source_type` | Operational record, specification, SOP, test method, COA, or other approved document |
| `source_id` | Stable source identifier |
| `business_context` | Sample, batch, product, customer, organization, and facility identifiers as applicable |
| `document_version` | Document/version/revision identity where relevant |
| `effective_context` | Effective date or applicability window where available |
| `scope` | Organization/facility and retrieval scope |
| `content` | Bounded structured facts or approved retrieved passage |
| `citation` | Stable citation metadata or retrieval reference |
| `retrieved_at` | Retrieval timestamp |
| `eligibility` | Authorization/governance eligibility result or trusted provider assertion |

The user-facing response should clearly separate:

1. **Answer:** concise response to the question.
2. **Findings:** relevant recorded facts and evidence-backed interpretation.
3. **Sources:** citations to the operational records and/or approved document passages.
4. **Evidence gaps:** requested evidence that was not found, was not eligible, or could not be verified.
5. **Limitations:** ambiguity, conflicting versions, missing effective dates, incomplete context, or other qualifications.

The model must not fabricate a source, revision, measurement, approval, batch association, or citation. If evidence is insufficient, it must say so rather than filling gaps with generic assumptions.

## 10. Security, authorization, and safety controls

- Authentication is established by the backend-managed session and authenticated-principal dependency.
- Organization, membership, actor, and facility scope are resolved server-side.
- Each operational evidence provider uses authorized application services; the assistant does not read database tables directly.
- Document retrieval independently enforces retrieval permission, MQT Quality scope, governance approval, and facility/tenant restrictions.
- The model receives only the bounded evidence the server has authorized for the request.
- Client-supplied IDs are lookup inputs, not proof of access.
- Cross-organization or unauthorized resources must not be disclosed; not-found behavior should avoid leaking their existence where the API contract requires it.
- The conversational path is read-only.
- The assistant cannot record measurements, alter inspection outcomes, create or decide dispositions, approve documents, revoke documents, or release holds.
- Human approval and existing deterministic business services remain authoritative for consequential workflow transitions.
- Logs must not contain API keys, session tokens, credentials, or unnecessary sensitive source payloads.

## 11. Failure handling and abstention

| Condition | Expected behavior |
|---|---|
| Missing or invalid business identifier | Return request validation/not-found behavior defined by the API contract |
| User lacks access to a sample, batch, facility, or document | Deny or return non-disclosing not-found behavior; do not ask the model to work around authorization |
| No eligible approved document | State that no eligible approved source was found; do not retrieve unapproved content |
| Operational evidence provider unavailable | Return a clear partial/failed response according to endpoint contract; do not imply the evidence was checked |
| Embedding/retrieval dependency unavailable | Report retrieval limitation; do not silently replace governed retrieval with unrestricted database or filesystem access |
| Conflicting document revisions | Apply deterministic applicability/current-version rules; if conflict remains unresolved, disclose it and abstain from a definitive conclusion |
| Missing COA or batch association | Report the verified gap; do not infer COA availability or create an association |
| Invalid or unsupported model citations | Reject/repair only from the supplied evidence set; otherwise return an insufficient-evidence response |
| Model provider timeout/error | Return controlled service failure or documented fallback; never fabricate an answer |

A partial answer must identify which evidence sources were successfully checked and which were not.

## 12. Current implementation alignment

The following is the documented implementation baseline on `main`; it is not a claim that every target-architecture refinement or end-to-end combination has been completed.

| Capability | Current status |
|---|---|
| Unified conversational endpoint `POST /api/v1/quality/assistant` | Implemented |
| General MQT question-answering workflow | Implemented |
| Optional sample and batch context resolution | Implemented; broader combined-context acceptance remains to be validated |
| Customer/product specification resolution | Implemented; UI currently permits a customer without a product while the API requires both, which can produce HTTP 422 |
| Governed MQT document retrieval integration | Implemented; retrieval-quality and document-specific validation remain open |
| Sample-specific fixed-tool investigation workflow | Implemented as a separate constrained API workflow |
| Provider-neutral AI gateway with Gemini adapter | Implemented |
| Unified response and citation behavior | Implemented baseline; broader evidence-synthesis and citation acceptance remains open |
| Explicit intent-to-evidence planning contract | Target refinement; do not assume a general autonomous planner exists |
| Normalized evidence envelope across all providers | Target refinement; verify actual source contracts before implementation |
| Comprehensive conflict-resolution and partial-source failure tests | Open validation |
| Dedicated tenant/facility isolation acceptance for every evidence combination | Open validation |
| Live operator/browser acceptance and end-to-end demonstration | Open validation |

For exact routes, code references, and historical test traceability, see [Quality Team Agent — Tool Workflow, Routes, and Validation](stage-10-quality-assistant-tools.md). For observed retrieval results and priorities, see [Quality Team Agent — Requirements, Gaps, and Future Development](quality-team-agent-requirements-and-roadmap.md).

## 13. Recommended implementation increments

These increments are proposed engineering work. They do not authorize code changes or schema changes.

### Increment A — Formalize orchestration contract

- Document request context, supported intents, source-provider interfaces, and normalized evidence metadata.
- Define deterministic validation for supported context combinations.
- Resolve the customer-without-product frontend/API mismatch.
- Keep the current unified endpoint as the sole conversational entry point.

### Increment B — Make source planning explicit

- Add a bounded intent/context classification result.
- Map supported intents to an allow-listed set of evidence providers.
- Ensure provider invocation is deterministic, authorization-aware, and limited to the minimum relevant sources.
- Do not expose arbitrary tool selection to the model.

### Increment C — Normalize and validate evidence

- Define a shared evidence envelope and citation contract.
- Preserve source identifiers, revision/version, applicability, facility scope, and retrieval provenance.
- Add conflict and missing-evidence handling.
- Ensure partial-source failures are visible in the final answer.

### Increment D — Expand evaluation and acceptance

- Add tests for general, sample, batch, customer/product, and combined operational-plus-document questions.
- Verify authorization and facility isolation across each source combination.
- Verify latest-approved document behavior, superseded/unapproved exclusion, and citation correctness.
- Test conflicting revisions, missing COA evidence, retrieval outages, model timeouts, and insufficient-evidence abstention.
- Complete live operator/browser acceptance and record evidence against the exact commit.

## 14. Acceptance criteria

The unified architecture is ready for broader acceptance when all of the following are demonstrated:

- One user-facing conversational experience and one primary conversational endpoint are used across supported question types.
- The system selects relevant evidence providers without creating separate conversational agents.
- Every provider enforces tenant, facility, and permission boundaries.
- The LLM receives only server-authorized, bounded evidence and cannot access the database directly.
- Governed retrieval excludes unapproved, revoked, superseded, unavailable, or out-of-scope documents according to the authoritative lifecycle rules.
- Combined operational/document answers cite both evidence classes correctly.
- Missing, conflicting, and unavailable evidence is disclosed; unsupported questions produce a clear abstention.
- The assistant cannot mutate quality records or execute approval/release actions.
- Automated tests and live acceptance cover supported contexts, failure modes, and authorization boundaries.
- Verification results are tied to the exact commit evaluated.

## 15. Architecture decisions

| Decision | Direction |
|---|---|
| Conversational agent count | One Unified Quality Team Agent |
| Conversational API | `POST /api/v1/quality/assistant` |
| Runtime style | One server-controlled orchestration flow in the modular monolith |
| Evidence access | Bounded application services and Governed MQT Quality-Document Retrieval |
| Tool selection | Server-side allow-list and deterministic context resolution |
| AI provider | Provider-neutral gateway; Gemini adapter initially |
| Vector retrieval | PostgreSQL/pgvector with Gemini embeddings |
| Initial scope | MQT Quality only |
| Governance | Explicit human approval; versioned lifecycle |
| Write authority | None for the conversational agent |
| Consequential decisions | Existing deterministic workflow and authorized human approvers |

## 16. Related documentation

- [Release 1 — AI-Assisted Manufacturing Quality Disposition](README.md)
- [Quality Team Agent — Requirements, Gaps, and Future Development](quality-team-agent-requirements-and-roadmap.md)
- [Quality Team Agent — Tool Workflow, Routes, and Validation](stage-10-quality-assistant-tools.md)
- [Governed MQT Quality-Document Retrieval — Requirements and Design](stage-9-rag-quality-requirements.md)
- [Governed MQT Quality-Document Retrieval — Implementation and Validation Guide](stage-9-implementation-and-validation.md)
- [Developer documentation index](../../README.md)
