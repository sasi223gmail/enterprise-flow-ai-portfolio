# Stage 9 — Governed AI Retrieval for Manufacturing Quality

## The business problem

Manufacturing Quality teams work with product specifications, customer requirements, test methods, procedures, inspection results, and quality investigations. The evidence is often distributed across multiple documents and versions. Finding the correct requirement—and proving which approved source supports a decision—takes time and creates risk when an obsolete or unauthorized document is used.

## What Stage 9 is building

Stage 9 adds a governed evidence-retrieval capability to the EnterpriseFlow AI Quality Team Assistant. A Quality user can ask a question about a product, test, or investigation. The system searches only approved MQT quality documents that the user is authorized to access, then returns traceable source passages for the assistant to explain.

The design is intentionally narrow: MQT quality documents only. It is not an unrestricted enterprise chatbot.

## How it works

1. A quality document and its exact version are registered.
2. The document text is extracted and stored with processing status.
3. Text is divided into versioned chunks while retaining page and section provenance.
4. Gemini creates document embeddings through a provider-neutral AI interface.
5. PostgreSQL with pgvector stores the 768-dimensional vectors.
6. A qualified human reviews and approves the exact versioned chunk set for retrieval.
7. When an authorized user asks a question, the query is embedded and matched against currently approved evidence.
8. The assistant uses the retrieved evidence and provides source citations. If the evidence is missing or insufficient, it must say so.

<details>
<summary>Technology and engineering controls</summary>

- PostgreSQL and pgvector for tenant-scoped vector storage and similarity search.
- Gemini `gemini-embedding-2` for embeddings, with exactly 768 dimensions.
- Provider-neutral embedding gateway to isolate application logic from vendor SDK details.
- Separate chunk and embedding state machines.
- Claim tokens and leases to prevent competing workers from corrupting embedding jobs.
- Atomic persistence so partial embedding sets cannot become searchable.
- Append-only human approval and revocation history for exact source versions.
- Organization and facility authorization on retrieval.
- Page/section provenance for source traceability.
- Unit and PostgreSQL integration tests for lifecycle, authorization, and persistence.

</details>

## Why governance matters

A vector match is not permission to use a document. A document becomes retrievable only after its source version is valid, extraction and chunking have succeeded, all embeddings are persisted, and a human has approved the exact chunk set. Revocation immediately removes it from future retrieval eligibility.

The AI assistant is an evidence assistant—not the quality authority. It cannot change test results, approve a disposition, release a quality hold, or release a batch. Those actions remain in the existing deterministic MQT workflow and require the appropriate human authorization.

## Current implementation status

The current Stage 9 branch contains the database models and migrations, extraction/chunking services, Gemini embedding adapter, embedding lifecycle and atomic persistence, human retrieval governance, and an authorization-aware pgvector retrieval service.

The remaining work is to expose retrieval through a typed FastAPI endpoint, connect query embeddings and grounded answer generation, return user-visible citations, add end-to-end retrieval/answer evaluation, and complete the integrated demonstration. Database readiness is still tracked separately and must be confirmed with fresh read-only evidence before release.

See the [Stage 9 implementation and validation guide](developer/releases/release-1-quality-disposition/stage-9-implementation-and-validation.md) for detailed requirements, architecture, file inventory, test coverage, commands, and release gates.

## What this demonstrates to engineering leaders and recruiters

Stage 9 is an example of applying AI to a real enterprise workflow while preserving security and business control. It demonstrates requirements translation, domain-specific architecture, provider-neutral AI integration, vector search, data lifecycle design, RBAC, human-in-the-loop governance, resiliency, provenance, and automated testing.

The engineering objective is not simply to make an LLM answer questions. It is to make the answer traceable to the correct approved evidence, accessible only to the right people, and safely separated from regulated quality decisions.
