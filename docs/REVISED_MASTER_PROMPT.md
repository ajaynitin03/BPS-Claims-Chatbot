# Revised implementation specification — Insurance Operations Copilot (synthetic prototype)

This replaces the original master prompt. Reasons for each change are in [ARCHITECTURE_REVIEW.md](ARCHITECTURE_REVIEW.md). Items marked **[P1+]** are out of scope for the first prototype.

## 1. Role and objective
Build a demonstrable, local-first underwriting workbench and claims triage assistant for an insurance BPS team, using only synthetic data. The organisation name ("USSA") is configurable. The prototype must show that approved rules and documents can later replace synthetic ones through configuration.

## 2. Non-negotiables
1. Every rule, record, document and output is labelled `SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.`
2. Deterministic code evaluates rules. An LLM never sets an outcome, status, coverage or payment.
3. No automated decline, claim approval or payment. Adverse findings go to a human.
4. Missing evidence is never an adverse finding.
5. Every feature works with no API key.
6. No real, confidential or personal data. The application refuses to start unless `DEMO_ONLY=true` and `ALLOW_REAL_DATA=false`.
7. No paid services.

## 3. Domain scope
Products: auto, homeowners, renters, landlord, life, each with its own fields, documents and rules. Life uses documentation and amount thresholds only. No protected attributes or proxies as criteria. Underwriting and claims are separate services, data and screens.

## 4. Workflow engine
- Sixteen scenarios (S01–S16) defined in YAML, with a closed condition language. No `eval`.
- Integrity facts (completeness, legibility, identity, ownership, contradictions, duplicates) are computed before the run.
- Outcomes: `PASS`, `FAIL`, `REFER`, `PENDING_EVIDENCE`, `NOT_APPLICABLE`; unexecuted: `SKIPPED_EARLY_TERMINATION`, `NOT_REACHED`; failure to evaluate: `ERROR`.
- Per-outcome transitions: next in order, forward jump, or terminal with final status. Backward routes are rejected.
- Soft outcomes continue so that one pass collects every issue.
- Final status: from the terminal transition, else ordered final-status rules.
- Each result records rule ID and version, inputs, evidence, reason, missing information, extraction confidence, destination, human-review flag and timestamp.
- Runs store a facts snapshot and a content-hashed rule snapshot, and can be replayed.

## 5. Data and knowledge
- Seeded generator: at least 100 applications and 30 claims, with expected outcomes assigned from case intent.
- Markdown knowledge with required frontmatter (ID, version, status, effective date, product, type, source type). Superseded and future-dated documents are excluded by default.
- Lexical retrieval (SQLite FTS5) behind a `Retriever` interface. **[P1+]** embeddings, pgvector, reranking.
- Knowledge text must be reviewed against rule configuration whenever either changes.

## 6. AI
- `google-genai`; model from `GEMINI_MODEL` (default `gemini-3.5-flash-lite`).
- Up to five keys; quota and cooldown per project group; unknown project means one shared bucket; 429 never rotates within a project; 401/403/invalid key rotates; bounded retries with jitter; self-imposed request budget.
- Uses: grounded Q&A, summaries, explanations, optional extraction cross-check. Not used for anything a rule or parser can do.
- Structured output validated by schema and by meaning (citations retrieved, evidence quotes present); one repair attempt; then discard and use the local fallback, visibly.
- Cache keyed on task, prompt version, model, redacted input and case version.
- Retrieved and uploaded text is delimited, instruction-like lines are removed, and the model has no tools.

## 7. Application
Sign-in, dashboard, inbox with filters, case workbench with route map and timetable, what-if simulator, duplicate comparison, documents with per-field accept/reject/correct, copilot, human review with reason codes, two-person approval, evidence follow-up, claims workspace, knowledge library, rule viewer, audit log with verification, synthetic reset. All metrics come from the database. Accessible (WCAG 2 AA automated checks), light and dark, usable at phone width, honours reduced motion.

## 8. Security
Backend-only keys from environment; session sign-in with hashed passwords and lockout; role and authority checks server-side; two-person approval for declines and overrides; upload type, size and content checks with optional Defender scan; server-generated filenames; PII redaction before AI calls; refusal of SSN or card patterns; custom header on state changes; content security policy; trusted hosts; loopback binding; correlation IDs; rate limits; hash-chained audit; retention purge. **[P1+]** SSO, encryption at rest, write-once audit storage.

## 9. Stack
Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, SQLite (PostgreSQL via `DATABASE_URL`), database-backed job queue, Windows OCR, optional local embeddings (fastembed), React 18, TypeScript, Vite 5, pytest. The backend serves the built interface. Not used: LangGraph, agents, Chroma, Redis, Celery, Docker, graph database, MCP. **[P1+]** MCP tool surface, Microsoft 365 adapters.

## 10. Acceptance criteria
1. `APP-DEMO-01` stops after S01 with 15 scenarios skipped.
2. `APP-DEMO-02` executes all 16 and is ready for the underwriter.
3. `APP-DEMO-03` awaits evidence with the missing document named and no adverse finding.
4. `APP-DEMO-04` goes to human review naming the conflicting fields.
5. All generated applications reach their expected status.
6. Replay reproduces a stored run.
7. Citations are a subset of retrieved sources; off-topic questions are refused; unanswerable-question behaviour is measured and reported.
8. Current document versions win over superseded ones.
9. The test suite passes with no keys and no network access to Google.
10. A 429 cools down all keys in that project.
11. One PowerShell script starts the application on Windows without admin rights, Docker or WSL, from a clean copy.
12. A decline cannot take effect without two different people; a user without authority is refused.
13. Editing any audit record is detected.
14. The suite passes on both SQLite and PostgreSQL.

## 11. Delivery order
Engine and tests → synthetic data → API → retrieval → AI layer → UI → browser walkthrough of all demos → documentation with limitations. Fix failures before moving on. Report anything unbuilt or unverified.
