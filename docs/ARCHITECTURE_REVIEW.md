# Independent Architecture Review — USSA Insurance Operations Copilot

*Review date: 2026-11-27. Scope: the master build prompt and the review brief. Everything in this prototype is synthetic and illustrative. None of it is USSA policy.*

**Overall rating of the original specification: 6.5 / 10.** (This rates the specification, not the build. Section 14 records what was done afterwards.)
The intent is strong. The spec gets three important things right: it keeps rules deterministic, it states the per-project quota rule, and it insists on honesty labelling. It loses points for:

- Overengineering: LangGraph, Alembic, Chroma, a PostgreSQL job queue, and around 20 tables for a demo.
- Under-specified workflow semantics: what "continue after PENDING" means, the difference between "skipped" and "not reached", and how the final status is derived.
- A fast-track gate that, as written, bypasses identity, duplicate and contradiction checks.
- No acceptance criteria.
- An implicit assumption that the free tier can serve a live stakeholder demo reliably.

---

## 1. Architecture assessment

| # | Finding | Severity | Why it matters |
|---|---|---|---|
| A1 | **The fast-track gate (S01) runs before the integrity checks (S03, S12, S13, S14).** If S01 can pass on application fields alone, a duplicate or contradictory application gets a terminal PASS. | High | Straight-through processing in industry requires *clean data*, not fewer checks. **Fix:** derive integrity facts (missing fields and documents, legibility, duplicates, contradictions) deterministically *before* the workflow, and have S01 consume them. Early termination then skips *scenario executions*, not *data validation*. |
| A2 | **Workflow semantics are undefined.** Does PENDING_EVIDENCE stop the workflow? If it stops at the first gap, the applicant is asked for documents one at a time ("ping-pong"), which is poor operations. | High | **Fix:** each transition is configured as `next` / `jump` / `terminal`, and *soft* outcomes continue so that the run collects every issue in one pass. The final status comes from configured status rules over run-level facts (`run.count.REFER`, etc.). |
| A3 | **The outcome set is incomplete.** There is no way to show a scenario that routing jumped over (different from early termination), and no execution error state. | Medium | **Add** `NOT_REACHED` and `ERROR` alongside `SKIPPED_EARLY_TERMINATION`. The timeline then explains every one of the 16 slots honestly. |
| A4 | **FAIL routes to a "simulated decline recommendation".** An automated adverse decision raises adverse-action and fairness obligations, and the NAIC AI Model Bulletin expects governance and human accountability. | High | **Fix:** FAIL never terminates as a decline. It routes to a *human decline review* status. The system only ever recommends. |
| A5 | **Configuration and DB rule tables are redundant** (`scenario_definitions` and `scenario_rule_versions` alongside YAML). | Medium | **Fix:** YAML is the source of truth. On load, the config is validated, content-hashed and snapshotted into `rule_config_versions`, and every run references the snapshot hash. A replay endpoint proves a run is reproducible from (facts snapshot + config snapshot). |
| A6 | **One relational table per product would multiply schema.** | Medium | **Fix:** product-specific payloads are JSON, validated against product schema YAML. Common entities (applicant, application, document, run) stay relational. |
| A7 | **The FTS index sits in the main DB, but PostgreSQL has no FTS5.** | Medium | **Fix:** the lexical index is a rebuildable artefact in its own SQLite file behind a `Retriever` interface. Document and chunk metadata used for citations lives in the main DB. A Postgres `tsvector`/pgvector retriever can be added later without touching callers. |
| A8 | **AI fallback behaviour is unspecified.** If quota is exhausted mid-demo, the copilot is dead. | High | **Fix:** a provider chain of Gemini → local deterministic fallback. Responses are visibly labelled with the provider that produced them. Never fake an LLM answer silently. |
| A9 | Hidden dependencies: Vite 7 needs Node ≥ 20.19 and this machine has **20.14**. Chroma pulls in onnxruntime and model downloads. sentence-transformers pulls in torch (~2 GB). | Medium | **Fix:** pin Vite 5, skip local embeddings for now, and stay pure-Python where possible (pypdf, not OCR stacks). |
| A10 | "Basic rate limiting" and "RBAC" lack a concrete model. | Low | **Fix:** an in-process token bucket on AI endpoints, plus a demo role model of processor → underwriter → supervisor → admin, asserted server-side per endpoint. |

**Bottlenecks:** at prototype scale the only real one is the Gemini quota. SQLite write locking is irrelevant for a single-user demo. Postgres is the path for concurrency.

## 2. Insurance domain assessment

- **Underwriting vs claims separation.** The separation is correct. The prototype keeps distinct services, tables, configuration (`configuration/claims/requirements.yaml`) and UI workspaces. They share only infrastructure: documents, the AI layer, the knowledge base and audit.
- **The 16 scenarios.** These are mostly *data-quality and file-preparation gates*, which is honest and appropriate when no rulebook exists. Real underwriting also includes rating, risk classification, inspections, third-party data (MVR, CLUE, prescription histories for life) and authority matrices. These are noted as integration points, not invented.
- **Product-specific logic.** Life is treated differently: evidence requirements scale with face amount, and there are beneficiary checks. No synthetic rule uses age, sex, health, or any protected or proxy attribute as a decision criterion.
- **Accountability.** Every human action needs a reason code and free text. Overrides create *new* decision records and never mutate scenario executions. A four-eyes control (an override needs supervisor role) is implemented through role gating. Full maker-checker on the same case is deferred.
- **Additions that make the demo convincing (built):**
  - a "Verify reproducibility" replay;
  - a rule-config version badge on every result;
  - an evidence request draft (mock, never sent);
  - an explanation of why each unexecuted scenario was not run.
- **Worth adding next (not built):** a side-by-side duplicate-pair view, maker-checker approval, SLA and ageing indicators on queues.
- **Are the questions in the brief answered?**
  - The five outcomes are *not* sufficient on their own; see A3.
  - Early termination is configurable per scenario and outcome, and a test re-routes it by editing configuration only.
  - Product logic is handled by per-product configuration plus `applies_to`, which is adequate for a prototype. Real rulebooks will probably need per-product workflow files and effective-dated selection.
  - Human accountability needs two-person approval for overrides before any production use.

## 3. AI architecture — technology verdicts

| Technology | Verdict | Reasoning |
|---|---|---|
| Deterministic rules engine (custom safe DSL in YAML) | **Essential** | Auditability needs a closed operator set and no `eval`. Drools or DMN engines are overkill and Java-centric. JSON-logic libraries are viable, but a 150-line validated DSL gives clearer errors. |
| Markdown + frontmatter for prose knowledge | **Essential** | Human-editable, diffable, and naturally chunkable by heading. |
| YAML for rules and schemas | **Essential** | Validated with Pydantic at load time, so a bad config fails fast. |
| SQLite FTS5 BM25 lexical retrieval | **Essential** | Zero-install on Windows (verified: SQLite 3.49 with FTS5). Insurance terms are lexical-heavy (ACV, ALE, VIN), so BM25 does well. |
| Vector DB (Chroma) | **Useful later**, not now | The knowledge base has fewer than 1,000 chunks. Chroma adds onnxruntime and model downloads, and gives little gain over BM25 on a synthetic corpus. |
| pgvector (when Postgres exists) | **Useful later** | It is the better enterprise path than Chroma: one database, transactional, with existing backup and RBAC. |
| Local embeddings | **Useful later** | Needs torch. Add hybrid retrieval with reciprocal-rank fusion when a real corpus arrives. |
| Reranker (cross-encoder) | **Useful later** | Only pays off at corpus scale. |
| LangGraph | **Remove** | The workflow is a deterministic state machine. The AI tasks are single-shot (extract, summarise, answer). LangGraph adds a dependency and hides control flow without adding value here. |
| "AI agents" | **Remove** | No task needs autonomous tool selection. Ordinary service orchestration is more auditable. |
| MCP | **Useful later** | Integration adapters are clean interfaces, so they can be exposed over MCP once integrations are approved. |
| Document intelligence | **Essential (scoped)** | Deterministic labelled-field parsing first, with Gemini structured extraction as an option. OCR and images are deferred. |
| Evaluation harness | **Essential** | Expected outcomes are generated from *archetype intent*, independently of the engine, so tests are not tautological. Retrieval is measured with hit@k on a gold question set. |
| Observability | **Essential (light)** | Correlation IDs, `ai_runs`, `api_usage_logs` and `audit_logs`. OpenTelemetry comes later. |
| Alembic | **Defer** | The schema is unstable and "reset demo" rebuilds the DB. Models are kept Alembic-ready. Add a baseline migration once the schema freezes. |
| PostgreSQL `SKIP LOCKED` job queue | **Defer** | All demo operations finish in under 2 seconds locally. A `jobs` table records long operations (reset, re-index) synchronously. |

## 4. Gemini free-tier feasibility

- **Quota.** Rate limits are applied **per project, not per API key**, and Google says free-tier limits are not guaranteed ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)). Five keys in one project give **one** quota. Forum reports describe free-tier daily limits being cut sharply without notice.
- **Model availability.** `gemini-3.8-flash` is listed as free of charge on the [pricing page](https://ai.google.dev/gemini-api/docs/pricing). It must still stay configurable, and the app must survive a 404 (model withdrawn) by degrading to local mode.
- **Implications for the design:**
  1. **A live demo must never depend on Gemini.** The local fallback covers every feature.
  2. **No LLM for:** completeness, required-document checks, duplicate detection (fuzzy matching), date and amount comparisons, routing, status, metrics, or extracting labelled fields from templated documents.
  3. **LLM for:** grounded Q&A, narrative summaries, explanations, and free-text extraction.
  4. **Cache** keyed on (task, prompt version, model, SHA-256 of the redacted inputs, including the case version). This makes repeated demo clicks free.
  5. **Context budget.** Top-5 chunks capped at about 6k characters, and `max_output_tokens` capped per task.
  6. **A 429** puts the *project bucket* into a cooldown (honouring the server's `retryDelay` when present, otherwise exponential backoff with jitter). Rotation happens only on credential faults (401/403) or to a key in a *different* configured project.
  7. **A daily request budget** that the app enforces on itself, below Google's limit.

## 5. Security and governance

| Control | Prototype | Needs real infrastructure |
|---|---|---|
| Authentication | Demo user switcher (header), clearly labelled as not real auth | Entra ID / OIDC SSO, MFA |
| Authorisation | Server-side role checks per endpoint | Policy engine, row-level (book of business) access |
| PII | Synthetic-only mode; regex redaction (email, phone, SSN pattern, card) before AI calls; synthetic attestation required on upload | DLP, approved LLM tenancy (Vertex AI with DPA), data residency |
| Document security | Type allow-list (.txt/.md/.pdf/.json), 5 MB limit, SHA-256, stored outside the web root, no execution | AV scanning, encryption at rest, retention schedules |
| Prompt injection | Retrieved text wrapped as delimited data; injection-pattern detector neutralises and flags; the model can only cite retrieved IDs (validated); no tools are exposed to the model | Red-team testing, content-safety service |
| Traceability | Every AI run records model, prompt version, input hash, retrieved references, validation status | Model risk management inventory (NAIC bulletin) |
| Rule versioning | Content-hashed config snapshots, runs pinned to a hash, replay | Change-approval workflow for rule edits |
| Data retention | Reset wipes everything; raw AI output stored redacted | Formal retention policy and legal hold |
| Responsible AI | No protected or proxy attributes; AI never changes status; every AI output labelled | Bias testing, adverse-action processes, governance board |

**Production readiness:** this is a *demonstration foundation*, not production. It must not process real data until enterprise security approval is in place.

## 6. Development feasibility (Windows, small team)

It is feasible with the reductions above. The risky areas are workflow semantics (now defined in §8.2), the honesty of the Gemini fallback, and Node 20.14 / Vite compatibility (pinned to Vite 5). Implementation order: engine and tests → synthetic data with expected outcomes → API → retrieval → AI layer → UI → demo hardening.

## 7. Industry benchmarking (public information only)

Vendor pages are marketing material; their claims were not independently verified.

| Public example | What the source says | Relevance here |
|---|---|---|
| [Swiss Re MagnumXP](https://www.swissre.com/reinsurance/life-and-health/solutions/magnum.html) | An automated life underwriting assessment engine, API-driven, connecting to data providers and underwriting workbenches | Separating the rules engine from the workbench is an established pattern |
| [Munich Re ALLFINANZ](https://www.munichre.com/automation-solutions/en/allfinanz.html) | A rules-engine underwriting platform where insurers bring or adopt a rulebook and authorised users build, test and publish rules | Rules as managed configuration, with a publishing step that this prototype lacks |
| [Lemonade claims bot](https://www.lemonade.com/blog/secret-behind-lemonades-instant-insurance/) | Automates some claim approvals and payments and escalates others to people | Our scope (triage and summary only) is deliberately more conservative |
| [NAIC Model Bulletin on insurers' use of AI](https://content.naic.org/article/naic-members-approve-model-bulletin-use-ai-insurers) ([adoption map](https://content.naic.org/sites/default/files/legal-adoption-map-ai-model-bulletin.pdf)) | Adopted December 2023, since adopted by many US states; expects a written AI programme, governance and documentation | Audit trail and human review support these expectations but do not satisfy them alone |

*My recommendation, not a documented industry fact:* retrieval over approved, versioned documents with citations is a sensible design for an internal knowledge assistant, and its main hazard is citing superseded content, so status and version filtering are enforced.

Nothing here implies that the prototype resembles any insurer's internal systems.

## 8. Challenges to the master prompt

1. **Contradiction.** "FAIL → simulated decline" conflicts with "human accountability". *Rewritten:* FAIL → human decline review.
2. **Ambiguity.** PENDING_EVIDENCE routing. *Defined:* it continues and accumulates, and the final status is AWAITING_EVIDENCE.
3. **Unrealistic.** "Functional Gemini integration" as a demo dependency. *Rewritten:* Gemini is optional and enhances the demo; local fallback is mandatory.
4. **Overreach.** Chroma, LangGraph, Alembic and the SKIP LOCKED queue in a first prototype. *Deferred,* with interfaces kept.
5. **Missing acceptance criteria.** Added in §9 below.
6. **"Confidence in extracted information".** This is meaningless without a method. *Defined:* deterministic labelled extraction = 0.95; AI extraction = the model's self-report capped at 0.8 and flagged for review; a correction by a human reviewer = 1.0.
7. **"PostgreSQL preferred".** Not installed. *Rewritten:* the default is SQLite, PostgreSQL is supported via `DATABASE_URL` (portable SQLAlchemy types), and Postgres is untested in this environment.
8. **Scenario 15 vs 16 overlap.** *Defined:* S15 aggregates referral triggers (authority limits plus earlier REFER/FAIL); S16 aggregates evidence state and emits the readiness verdict.
9. **"Accept/reject AI-assisted extraction".** Needs a target. *Defined:* per-field review state on `document_extractions`.

---

## 9. Final architecture and revised specification

### 9.1 Stack (retain / replace / remove / introduce)
- **Retain:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite (default), `google-genai`, pytest, React 18, TypeScript, Vite.
- **Pin:** Vite 5 (because of Node 20.14).
- **Remove (for now):** LangGraph, Chroma, Alembic, MCP, Redis, Celery.
- **Introduce:**
  - a safe condition DSL;
  - a config snapshot hash;
  - a dedicated FTS5 index file;
  - a provider chain with local fallback;
  - a project-bucket quota manager;
  - an AI response cache table;
  - pypdf for PDF text.

### 9.2 Workflow semantics
- **Execution order.** A run starts at `workflow.start`. Each scenario either evaluates or is `NOT_APPLICABLE`, based on its `applies_to` product lines. Ordered rules are tried in turn and the first match wins; otherwise the `default` rule applies.
- **Transitions.** Each scenario has a transition per outcome: `{next: Sxx}`, `{terminal: true, final_status: X}`, or the default "next in catalogue order".
- **Unexecuted slots.**
  - After a terminal transition, remaining scenarios are `SKIPPED_EARLY_TERMINATION`.
  - Scenarios jumped over are `NOT_REACHED`.
- **Run facts.** Run-level facts (`run.count.<OUTCOME>`, `run.referred`) are visible to later scenarios.
- **Final status.** Comes from the terminal transition, or from `workflow.final_status_rules`, which are evaluated in order.
- **Safety.** The config validator rejects unknown targets and unreachable cycles. The engine also has a step limit.

### 9.3 Data model (implemented)
- `users`
- `applicants`
- `applications` (JSON payload, version)
- `documents` (application or claim owner)
- `document_extractions`
- `rule_config_versions`
- `workflow_runs`
- `scenario_executions`
- `workflow_transitions`
- `underwriting_decisions`
- `human_reviews`
- `claims`
- `knowledge_documents`
- `knowledge_chunks`
- `ai_runs`
- `ai_cache`
- `api_usage_logs`
- `audit_logs`
- `jobs`

Products are configuration, not a table.

### 9.4 Acceptance criteria (tested)
1. `APP-DEMO-01` runs S01 → PASS, and S02–S16 are recorded as `SKIPPED_EARLY_TERMINATION`.
2. `APP-DEMO-02` executes all 16 scenarios and reaches `READY_FOR_UNDERWRITER`.
3. `APP-DEMO-03` ends `AWAITING_EVIDENCE`, with the missing documents listed and no FAIL outcome.
4. `APP-DEMO-04` ends `HUMAN_REVIEW`, with S14 REFER naming the conflicting fields.
5. The 100 generated applications match their archetype-expected final status.
6. Replaying a stored run reproduces identical outcomes.
7. Copilot answers cite only retrieved chunk IDs, and an out-of-scope question returns "insufficient information".
8. The renters question returns the v1.1 limit ($75,000), not the superseded v1.0 limit.
9. Every feature works with no API keys (mock / local mode).
10. A 429 on project P puts every key of P into cooldown, and no other key of P is tried.

### 9.5 Roadmap
- **P0 (this build):** engine, configuration, synthetic data, API, retrieval, AI layer with fallback, workbench UI, audit, tests, start script, docs.
- **P1 (once business data is available):** replace the YAML scenarios with approved rules, a rule-authoring UI with approval workflow, a Postgres deployment with Alembic baseline, SSO.
- **P2:** hybrid retrieval (pgvector + BM25 with reciprocal-rank fusion), OCR and image documents, durable job queue, an M365/SharePoint adapter, an MCP tool surface, OpenTelemetry.
- **P3:** model-risk governance artefacts, bias testing, production hardening, an enterprise LLM tenancy.

The revised specification is this document plus [README.md](../README.md) and [DEMO_GUIDE.md](DEMO_GUIDE.md). The original master prompt applies wherever this review does not amend it.

---

## 10. The ten most important improvements

1. Compute integrity facts before the workflow so fast track cannot bypass them (A1).
2. Define workflow semantics: collect all gaps in one pass; distinguish skipped, not reached and error (A2, A3).
3. Never auto-decline; route adverse findings to a human (A4).
4. Pin every run to a content-hashed rule snapshot and support replay (A5).
5. Make Gemini optional, with a labelled local fallback for every feature (A8).
6. Model quota per project, cool down the whole bucket on 429, and enforce a self-imposed budget.
7. Validate AI output semantically (citations must be retrieved; quotes must exist), not only by schema.
8. Remove LangGraph, agents, Chroma and the job queue until a requirement justifies them.
9. Label evaluation data independently of the engine, and measure unanswerable questions as well as answerable ones.
10. Treat the knowledge base as controlled content: it must be checked against rule configuration whenever either changes. This build found drift between the two; today the check is manual.

## 11. Further technology verdicts

| Technology | Verdict |
|---|---|
| FastAPI, Pydantic, SQLAlchemy | Essential. Retain |
| React, TypeScript, Vite 5 | Essential. Retain (hand-written CSS; no component library needed yet) |
| SQLite | Essential for local demo |
| PostgreSQL | Useful later (multi-user, concurrency, pgvector) |
| Docker | Unnecessary now; useful for deployment |
| Redis, Celery, graph database | Unnecessary |

## 12. Recommended architecture

```
React workbench (Vite)  --/api proxy-->  FastAPI (127.0.0.1)
                                          |
        +-----------------+---------------+-----------------+------------------+
        |                 |               |                 |                  |
  Underwriting       Claims triage   Knowledge/RAG      AI service        Audit + review
  facts -> engine    completeness    FTS5 retriever     cache -> redact
        |            checks               |             -> Gemini -> validate
  YAML rules +            |          Markdown KB        -> local fallback
  hashed snapshots        |               |                 |
        +-----------------+------- SQLite (PostgreSQL later) ---------------+
  Integration adapters (mock only): email now; SharePoint, Teams, policy systems later
```

Boundaries that matter: the engine imports no database or AI code; the AI service cannot change case state; retrieval sits behind a `Retriever` protocol.

## 13. A note on the two instructions

The review brief said not to implement yet; the covering instruction said to continue into implementation without waiting for approval. The covering instruction was followed. This review was written first and the build follows it.

---

## 14. Status after the second build iteration (2026-11-28)

Sections 1–13 record the position at the first build. Several deferrals have since been reversed.

| Earlier position | Now |
|---|---|
| Demo user switcher, not authentication | Local sessions: password hashing, HttpOnly cookie, lockout. Enterprise SSO still needed |
| No two-person approval or authority levels | Enforced from `configuration/governance.yaml` |
| No evidence follow-up tracking | Due and reminder dates with on-track, reminder-due and overdue states |
| No OCR or Word documents | Windows OCR for scans, DOCX supported, expiry and unsigned checks |
| Alembic deferred | Baseline migration; a test fails on drift |
| Job queue deferred | Database-backed queue (`SKIP LOCKED` on PostgreSQL) used for batch evaluation |
| PostgreSQL untested | Full test suite passes on PostgreSQL 16. A reset deadlock found there was fixed |
| Vector search deferred | Optional local embeddings fused with keyword search, loaded only when memory allows |
| Weak refusal of unanswerable questions (2 of 5) | 5 of 5 on the development set, 5 of 6 held out |
| Audit trail lost on reset | Hash-chained, verifiable, archived before reset |
| No malware scan or retention | Defender scan when present; retention purge |
| LangGraph, agents, MCP, Redis, Celery, graph database | Still not used, for the reasons in section 3 |

**Still open, and not fixable inside the prototype:** real business rules and data; live Gemini verification (needs a key); enterprise SSO; encryption at rest and write-once audit storage; real integrations; security testing, bias testing and model-risk approval.

**Lessons from this iteration.**
- Optional AI components must be sized to the target machine. The embedding model cost about 400 MB and exhausted memory on a 6 GB laptop.
- Serving the built interface from the backend removed a second runtime process from presentations.
- Browser testing found defects the unit tests could not: a journey animation that never finished, and every result stamp rendering grey.
