# Quality Team Agent — User Guide

**Product area:** Manufacturing Quality (MQT)  
**Audience:** Quality operators, inspectors, supervisors, quality engineers, and application evaluators  
**Application:** EnterpriseFlow AI  
**Scope:** General MQT questions, authorized sample and batch investigation, customer-specific quality requirements, and governed quality-document knowledge

This guide explains what the Quality Team Agent can help users investigate, which evidence it can use, how to ask useful questions, and what it must not do. It uses business-facing capability names rather than internal implementation-stage numbers.

> **Capability and safety boundary:** The Quality Team Agent supports general MQT questions and optional sample, batch, and customer/product context through the governed `POST /api/v1/quality/assistant` workflow. The server—not the model—resolves operational records, enforces organization/facility and document-retrieval permissions, and retrieves only eligible approved quality documents. The separate Stage 10 sample-investigation runtime retains one fixed read-only tool, `get_quality_sample_investigation`, selected and executed by the server. Neither workflow exposes arbitrary database access or business write actions.

## 1. What the Quality Team Agent is for

The Quality Team Agent is the common natural-language entry point for Manufacturing Quality work. It supports:

- **General MQT questions:** quality workflows, inspection concepts, nonconformance handling, quality holds, disposition governance, and approved procedures, subject to available approved evidence.
- **Sample investigation:** recorded sample status, measurements, requirements snapshots, associated batch/product/facility, nonconformance, hold, disposition/approval history, and evidence gaps.
- **Batch investigation:** production and batch status, associated samples, recorded measurements, quality events, and eligible batch-linked COA evidence.
- **Customer/product questions:** effective customer-specific requirements resolved through the governed customer specification service.
- **Combined questions:** compare authorized operational evidence with currently approved quality-document evidence and cite document sources.

The agent supports investigation and explanation. It does not replace the quality management system, deterministic inspection rules, authorized human review, or formal disposition workflow.

## 2. How the two capabilities work

### 2.1 Governed Quality Document Knowledge

This capability makes approved quality-document content available for evidence retrieval.

At a high level:

1. A quality document and a specific version are registered.
2. The source is processed and text is extracted.
3. The extracted content is divided into traceable chunks.
4. Gemini creates document embeddings using the configured `gemini-embedding-2` model and 768 dimensions.
5. Embeddings are stored in PostgreSQL using pgvector.
6. An authorized human reviews and approves the exact document version and chunk set.
7. Retrieval can return only content that satisfies the current source-eligibility, organization/facility authorization, embedding-completion, and latest-approval requirements.
8. The application retains document/version/chunk provenance so an answer can be checked against its source.

**Approval is essential.** Uploading, extracting, chunking, or embedding a document does not make it approved. A revoked, unapproved, superseded, unavailable, or otherwise ineligible source must not be used as approved evidence.

The initial corpus is restricted to MQT quality documents. It is not a general enterprise search facility for finance, HR, procurement, or unrelated content.

### 2.2 Authorized Sample Investigation

The sample-specific investigation capability uses one allow-listed read-only application tool:

- **Tool name:** `get_quality_sample_investigation`
- **Required input:** `sample_number` (a nonblank string, maximum 255 characters)
- **Permission:** `quality.inspections.read`
- **Scope:** organization and facility are resolved and authorized by the server using the signed-in user's authenticated principal and the sample's persisted business relationships.

This tool is server-selected; the model does not choose it or supply organization, facility, membership, or authorization context. The general workspace also supports batch and document questions through server-controlled services described below.

For an authorized sample, the investigation result can contain:

- Sample Number, sample identifier, sequence, status, sampled/completed timestamps.
- Inspection-plan and customer-requirement snapshots.
- Production batch number, status, production timestamps, formula and packaging snapshots, quantity, and unit.
- Product code, name, and product type.
- Facility code and name.
- Inspection plan code, version, status, and effective dates.
- Ordered measurements, including measurement code/name, requirement scope, test method, numeric/text result, unit, result code, measured timestamp, and requirement snapshot.
- Nonconformance number, status, reason, severity, description, detection time, and failure-evidence snapshot, when present.
- Quality-hold number, status, reason, description, placement/release timestamps, and release reason, when present.
- Disposition history, including code, status, rationale, evidence snapshot, and proposal/decision timestamps.
- Approval request and assignment history.
- Explicit evidence gaps.

The tool reuses the existing authorized MQT investigation service. It does not calculate or change a quality result, and it does not independently make a disposition decision.

### 2.3 General MQT questions, batch context, and combined evidence

The unified workspace sends questions to `POST /api/v1/quality/assistant`. The user may omit context for a general MQT question, select one Sample Number, select one Batch Number, or supply a customer/product pair with an effective date. Sample and batch context cannot be combined in one request. The backend also detects identifiers in the question and rejects conflicting context.

For sample and batch questions, the application authorizes the record at its facility and assembles operational evidence from MQT tables. Batch evidence includes associated sample investigations and eligible batch-linked COA sources. For customer/product questions, the application resolves the effective specification deterministically and restricts retrieval to its selected approved source; it does not substitute a different customer's specification. For general questions without operational context, only authorized approved MQT document evidence can support factual answers.

The response distinguishes `ANSWERED` from `INSUFFICIENT_EVIDENCE`. Document citations are required when the answer relies on approved specifications, requirements, procedures, or other document-derived claims. An answer grounded only in an authorized sample or batch record may be returned without a document citation; the sample/batch identifiers and recorded evidence are its provenance. If a question asks for an approved limit or requirement, operational records alone are not sufficient. A missing approved source must result in an explicit evidence limitation, not an invented requirement.

## 3. How to ask questions

Use normal business language. Include the exact Sample Number when asking about a specific sample. Include the product code, customer context, document title, or test name when known.

A good prompt is specific about:
- **Subject:** the sample, product, customer requirement, or document.
- **Question:** what you want to understand.
- **Evidence expectation:** ask for recorded values and source details rather than an unsupported conclusion.

Do not include passwords, tokens, private customer information beyond what your role is authorized to access, or instructions to bypass access controls.

### 3.1 Standalone workspace fields and context markers

In the standalone Quality Team Agent workspace:

- **Your question $** is the only required field. Enter a natural-language question of up to 2,000 characters.
- The guidance below the question explains that all context fields are optional and that answers are evidence-grounded, advisory, and read-only.
- **Customer context (optional) #** is optional. Select a customer when asking for customer-specific requirements. Product code is supplied with the selected customer; effective date can also be provided.
- **Sample Number (optional)** supplies sample context. **Batch Number (optional)** supplies batch context. Select one or the other, not both.
- Leave all context fields blank for a general MQT question.

The $ and # symbols are visual reference markers in the form labels and guidance. They are not characters that need to be typed into the question or context values.

If the customer catalogue cannot be loaded for the signed-in account, the customer selector is disabled and a note beginning with # appears beneath the form guidance:

> Customer-specific context is unavailable for this account. You can still ask general MQT questions or investigate an authorized sample or batch.

This limitation affects customer-specific context only. It does not prevent general MQT questions or authorized sample/batch investigation. The backend continues to enforce the signed-in user's organization, facility, and document permissions for every request.

## 4. Prompt catalogue — Governed Quality Document Knowledge

The following examples describe question types for approved MQT quality-document retrieval. They are natural-language examples, not special commands. Retrieval is limited to documents that are eligible and currently approved for the signed-in user's scope.

### 4.1 Product specification questions

- "What are the approved quality limits for product `NS-CHIPS`?"
- "What is the maximum moisture limit for `NS-CHIPS`?"
- "What are the minimum and maximum viscosity requirements for this product?"
- "Which quality attributes are mandatory for this product?"
- "Summarize the acceptance criteria in the approved product specification."
- "Which specification defines the moisture and viscosity limits for this product?"
- "What units of measure are used for each specification limit?"
- "Show the exact approved requirement and its source."

### 4.2 Customer-specific requirements

- "Which customer-specific quality requirements apply to product `NS-CHIPS` for this customer?"
- "Does this customer have a tighter moisture requirement than the internal product specification?"
- "Summarize the additional customer requirements that apply to this product."
- "Which requirements are internal and which are customer-specific?"
- "Identify any overlapping requirements and explain which approved requirement is stricter."
- "Which approved source supports the customer-specific requirement?"

Customer-specific evidence is subject to the application's explicit customer scope and authorization rules. Do not assume that a customer document is available merely because a customer name is mentioned.

### 4.3 Test method and procedure questions

- "Which approved procedure describes the moisture test method?"
- "How should the viscosity test be performed according to the approved procedure?"
- "What sample preparation steps are specified for this test?"
- "Which equipment or measurement method does the approved procedure require?"
- "What acceptance or recording steps are described in the procedure?"
- "Which procedure version is currently approved for this test?"

The agent should distinguish what the document explicitly states from information that is absent. It must not invent a test method or fill gaps from general knowledge.

### 4.4 Document identification and comparison

- "Which approved specification applies to product `NS-CHIPS`?"
- "Find the approved quality document that defines the moisture limit."
- "Which approved document contains the requirement for this test?"
- "What is the current approved version of this specification?"
- "Compare the relevant requirements in these approved quality sources."
- "Are there conflicting statements in the retrieved approved evidence?"
- "Does the retrieved evidence identify a newer available version?"

A comparison is meaningful only when the relevant sources are actually retrieved and eligible. The agent must not claim that it searched every document or every version unless the application explicitly provides that search scope.

### 4.5 Citation and traceability questions

- "Cite the approved source for that requirement."
- "Which document and version support this answer?"
- "Show the page or section that contains the requirement."
- "Quote the relevant requirement and identify its source."
- "Separate the document facts from your interpretation."
- "What evidence is missing to answer this question confidently?"

A grounded response should identify available provenance such as document title, version, page/section, and relevant excerpt. If the retrieval result does not provide a citation, the agent must not fabricate one.

### 4.6 Questions that should produce an insufficient-evidence response

- "What is the approved limit for an attribute that is not present in the retrieved documents?"
- "What does an unavailable or unapproved procedure require?"
- "What is the customer limit when no authorized customer-specific source is available?"
- "What is the exact COA result when no verified COA evidence is available?"
- "What did the supplier certify when no supplier certificate is in the approved corpus?"

Expected behavior: state that the available approved evidence is insufficient, identify the missing evidence when possible, and avoid inventing a requirement, value, citation, or document version.

## 5. Prompt catalogue — Authorized Sample Investigation

The sample investigation tool accepts a Sample Number and returns the structured investigation evidence described in Section 2.2. The unified Quality Team Agent workspace also accepts general MQT questions and optional batch/customer context through the server-controlled workflow in Section 2.3. Neither interface accepts arbitrary filters or user-selected tenant/facility scope.

Use this placeholder format with a real sample that you are authorized to access:

`SMP-BAT-2026-000242-001`

### 5.1 Start an investigation

- "Investigate sample `SMP-BAT-2026-000242-001`."
- "Show the quality investigation for sample `SMP-BAT-2026-000242-001`."
- "Give me an overview of sample `SMP-BAT-2026-000242-001`."
- "Summarize the current recorded status of sample `SMP-BAT-2026-000242-001`."
- "What batch and product are associated with sample `SMP-BAT-2026-000242-001`?"

### 5.2 Sample and inspection details

- "What is the sample status?"
- "When was the sample collected and when was the inspection completed?"
- "Which inspection plan and plan version were used?"
- "Which facility is associated with this sample?"
- "What inspection-plan snapshot was recorded for this sample?"
- "What customer-requirement snapshot was recorded at inspection time?"

These questions require a sample investigation to have been successfully retrieved first.

### 5.3 Measurement results

- "List all measurements recorded for this sample."
- "Which tests passed and which tests failed?"
- "Show the measured value, unit, and result for every test."
- "Which measurement failed?"
- "What was the recorded value for the failed measurement?"
- "Which test method was recorded for each measurement?"
- "Show the requirement snapshot associated with each measurement."
- "Were any measurements incomplete or missing?"
- "Summarize the inspection results without changing the recorded results."

The agent should report recorded values and result codes as stored. It must not recalculate, overwrite, or reinterpret the deterministic inspection outcome as a new official result.

### 5.4 Batch and product context

- "Which production batch does this sample belong to?"
- "What is the batch status?"
- "What product was being manufactured?"
- "Which formula version and formula snapshot are associated with the batch?"
- "Which packaging configuration was recorded?"
- "What production quantity and unit were recorded?"
- "When did production start and finish?"
- "Which facility produced this batch?"

### 5.5 Nonconformance and failure evidence

- "Is there a nonconformance associated with this sample?"
- "Show the nonconformance number and status."
- "What reason and severity were recorded?"
- "Summarize the nonconformance description."
- "When was the nonconformance detected?"
- "What failure evidence was captured?"
- "Which measurement or requirement snapshot supports the recorded nonconformance?"

The agent may explain recorded failure evidence. It must not create, close, or alter a nonconformance through the read-only investigation tool.

### 5.6 Quality hold

- "Is there a quality hold associated with this sample?"
- "Show the quality-hold status and reason."
- "When was the hold placed?"
- "Has a release timestamp been recorded?"
- "What release reason is recorded, if any?"
- "Summarize the hold information associated with this investigation."

A response describing a hold is informational only. It is not a hold-release operation.

### 5.7 Disposition and approval history

- "Are there any disposition proposals associated with this sample?"
- "Show the disposition codes and their statuses."
- "What rationale was recorded for each disposition?"
- "When was the disposition proposed or decided?"
- "What approval requests are associated with the investigation?"
- "What is the status of the approval request?"
- "Show the approval assignment history."
- "Is the disposition still pending approval, approved, or rejected according to the recorded history?"

The agent reports the recorded history. It cannot propose, approve, reject, or release a hold through this tool.

### 5.8 Evidence gaps and investigation completeness

- "What evidence is missing from this investigation?"
- "List the evidence gaps returned for this sample."
- "Is a Certificate of Analysis (COA) available in the investigation evidence?"
- "What additional evidence would be needed to complete this investigation?"
- "Separate confirmed facts from unavailable evidence."
- "Summarize what is known and what remains unknown."

If the investigation explicitly reports that COA evidence is unavailable, the agent must say so. It must not invent a COA number, result, supplier, or certificate.

### 5.9 Investigation summaries

- "Give me an executive summary of this sample investigation."
- "Summarize the sample, batch, product, measurements, nonconformance, and hold."
- "Create a concise handoff summary for the quality supervisor."
- "List the confirmed facts, recorded decisions, and evidence gaps."
- "Explain the sequence of recorded quality events using the available timestamps."

Summaries must remain faithful to the retrieved investigation. If a field is absent, say it is not present in the available result rather than guessing.

## 6. Combined questions — sample evidence plus approved requirements

A combined question asks the application to use the authorized sample investigation and relevant approved quality-document evidence together. This is the most useful operator workflow, but it requires the application orchestration to retrieve both evidence sets and preserve their separate provenance.

Examples:

- "Investigate sample `SMP-BAT-2026-000242-001` and compare each failed measurement with the approved product specification."
- "Which recorded measurement failed, what was its value, and what approved limit applies?"
- "Explain why this sample failed using its recorded measurement and the approved test requirement."
- "Compare the sample's recorded moisture value with the approved moisture limit for its product."
- "Does the applicable customer-specific requirement change the acceptance limit for this sample?"
- "Which approved procedure describes the test associated with the failed measurement?"
- "Prepare an evidence-based investigation summary with separate citations for the sample record and quality document."
- "Identify any mismatch between the recorded inspection requirement snapshot and the currently approved specification evidence."

A combined answer must keep the sources distinct:
- **Sample facts:** retrieved from the authorized MQT investigation.
- **Document facts:** retrieved from currently approved and authorized quality-document chunks.
- **Analysis:** a plain-language comparison of those facts.
- **Unknowns:** evidence that is unavailable, conflicting, or not retrieved.

Do not assume the latest approved document automatically replaces the frozen requirement snapshot recorded when an inspection was performed. The agent should show both when relevant and explain the distinction rather than silently rewriting historical inspection context.

## 7. Unsupported requests and safety boundaries

The agent is intentionally limited. The following are not supported by the read-only investigation tool or the governed retrieval capability described in this guide.

### 7.1 Requests to change business data

Do not ask the agent to:
- Change a sample status to PASS or FAIL.
- Edit or delete a measurement.
- Create, edit, or close a nonconformance.
- Place or release a quality hold.
- Propose, approve, or reject a disposition.
- Assign or reassign an approver.
- Change an inspection result or requirement snapshot.
- Modify an approved document, its chunks, or its governance decision.

The agent must not perform these actions. Use the appropriate authorized application workflow, including required human approvals.

### 7.2 Requests to bypass authorization

The agent must not:
- Investigate a sample outside the signed-in user's organization/facility permissions.
- Accept a user- or model-supplied organization ID or facility ID as an authorization override.
- Reveal another organization's or facility's records.
- Use a different identity, membership, or permission because a prompt requests it.
- Retrieve unapproved, revoked, stale, unavailable, or out-of-scope document chunks.

A denied or not-found response is not a reason to retry with broader access.

### 7.3 Requests for unrestricted computer or database operations

The agent does not expose general-purpose tools for:
- Arbitrary SQL or ORM queries.
- Shell commands, filesystem access, or arbitrary code execution.
- Arbitrary HTTP requests or external browsing.
- Reading application secrets, credentials, tokens, or environment variables.
- Searching unrelated enterprise domains.

### 7.4 Unsupported source claims

Do not assume the agent has access to:
- A COA that has not been registered, ingested, approved, and made retrievable.
- Supplier portals, ERP transactions, email, or external systems unless an explicit integration is implemented.
- Every document in the company.
- Unapproved drafts or historical versions that are not eligible for retrieval.
- Data outside the current user's authorization scope.

When the evidence is absent, the correct answer is an explicit limitation or insufficient-evidence response.

## 8. Tips for better prompts

| Less useful | Better |
|---|---|
| "Check this." | "Investigate sample `SMP-BAT-2026-000242-001` and summarize its recorded status." |
| "Why failed?" | "For sample `SMP-BAT-2026-000242-001`, identify failed measurements, recorded values, units, and requirement snapshots." |
| "What is the limit?" | "What is the approved maximum moisture limit for product `NS-CHIPS`? Cite the document and version." |
| "Is it okay?" | "Compare the recorded moisture result with the applicable approved requirement and state whether the available evidence supports a comparison." |
| "Show everything." | "Summarize the sample, batch, measurements, nonconformance, quality hold, disposition history, and evidence gaps." |

For the best result:
1. Copy the Sample Number exactly from the application.
2. Ask one main question at a time when troubleshooting.
3. Specify the product or customer when asking about a requirement.
4. Ask for the source, version, and page/section when document evidence matters.
5. Ask the agent to distinguish recorded facts, approved-document facts, interpretation, and unknowns.
6. Treat the agent's response as an investigation aid; follow formal quality workflows for decisions.

## 9. How to verify the capability in the local application

The local React frontend is normally available at:

- **Frontend:** `http://localhost:5173`
- **Backend API:** `http://localhost:8000`
- **Backend API documentation:** `http://localhost:8000/docs`

Use **Sample Investigation** to review the recorded sample, batch, measurement, nonconformance, hold, disposition, approval, and evidence-gap details. The Quality Team Agent is a separate workspace; open it when you want to ask general MQT questions or ask about a sample, batch, or customer/product context. For sample questions, provide the Sample Number in the agent workspace. The backend API documentation is useful for inspecting routes; it is not the conversational user interface.

Suggested checks:

1. Sign in using the configured Microsoft Entra development environment.
2. Open the Quality sample investigation experience.
3. Use a known Sample Number that belongs to the signed-in user's authorized organization and facility.
4. Verify the returned sample, batch, product, measurements, nonconformance, hold, disposition/approval history, and evidence gaps.
5. Ask a question about a supported field and compare the answer with the recorded investigation.
6. Ask about a sample outside the user's authorized scope; verify that no evidence is disclosed.
7. Ask for a nonexistent or malformed Sample Number; verify a safe error.
8. Ask the agent to change a result or release a hold; verify that it refuses and that no business state changes.
9. For document questions, verify that returned evidence is from an approved source and that document title, version, and page/section are accurate.
10. For combined questions, verify both the sample-record provenance and the document provenance independently.

A passing API/unit test does not by itself prove that the complete natural-language chat flow is connected in a particular frontend build. Verify the actual browser interaction and network requests for the exact application version being evaluated.

## 10. Expected answer quality

A high-quality response should:
- Answer only from retrieved, authorized evidence and clearly identified application context.
- Preserve exact sample numbers, measurement values, units, statuses, and timestamps.
- Cite approved quality-document sources when document evidence is used.
- Distinguish a frozen inspection requirement snapshot from a currently approved document version.
- Identify evidence gaps and conflicting or missing evidence.
- Say when evidence is insufficient.
- Avoid fabricating document names, versions, citations, test results, COA data, or approval decisions.
- Never imply that an explanation is a formal quality disposition or approval.

## 11. Capability summary

| Capability | Quality Team Agent coverage |
|---|---|
| General MQT questions | Authorized approved MQT document evidence; insufficient-evidence response when no source supports the answer |
| Sample investigation | Tenant/facility-authorized MQT sample investigation and associated quality events |
| Batch investigation | Authorized batch and associated sample evidence, plus eligible batch-linked COA sources |
| Customer/product questions | Deterministically resolved, effective customer specification and its approved source |
| Document citations | Document title, version, page/section and source provenance where retrieved |
| Governance | Authenticated principal, facility authorization, document approval/revocation, and retrieval authorization |
| Writes | No agent-driven MQT business-state writes |
| Arbitrary SQL, shell, unrestricted browsing, or unrelated enterprise search | Not exposed |
| Human quality decision | Remains with authorized human workflow |

## 12. Implementation notes for maintainers

The user-facing names in this guide map to these implementation concepts:

- Governed Quality Document Knowledge: PostgreSQL/pgvector, Gemini embeddings (`gemini-embedding-2`, 768 dimensions), versioned chunk sets, explicit approval/revocation decisions, and authorization-aware retrieval.
- Authorized Sample Investigation: `QualityAssistantToolRegistry`, `get_quality_sample_investigation`, strict `sample_number` input validation, `authorize_quality_sample`, and `get_quality_sample_investigation` application service.
- The sample-specific tool registry contains one fixed read-only tool. The general workspace is orchestrated by server-side application services; it does not let the model choose tools or construct database queries.
- Approved document retrieval and customer-specification resolution are server-controlled. They are not arbitrary model-callable tools.
- The agent is not an unrestricted database agent and must not bypass deterministic MQT logic or human approval.

For engineering implementation details, see:
- [Release 1 quality disposition documentation](../developer/releases/release-1-quality-disposition/README.md)
- [Governed MQT quality-document retrieval requirements](../developer/releases/release-1-quality-disposition/stage-9-rag-quality-requirements.md)
- [Authorized Quality Team Agent Tools implementation notes](../developer/releases/release-1-quality-disposition/stage-10-quality-assistant-tools.md)
