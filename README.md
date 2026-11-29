# USSA Underwriting Assistant

> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**
> Every rule, person, document and number in this application is invented. It makes no real insurance decisions and must never be given real data.

A working prototype of an assistant for a back-office **processing team** who check risks on insurance applications against 16 steps and mark them for the underwriter. Many have had no training, and most files finish early, so later steps are unfamiliar. The team keeps the assistant open beside their underwriting screen: it walks them through any step, keeps their checklist, and sends risks and finished files to the underwriter. A demonstration workbench (applications, claims, approvals, audit) surrounds it.

---

## Contents

1. [The idea in plain words](#1-the-idea-in-plain-words)
2. [Current status](#2-current-status)
3. [Start the application](#3-start-the-application)
4. [What you can do](#4-what-you-can-do)
5. [Who can do what](#5-who-can-do-what)
6. [How it works: the workflows](#6-how-it-works-the-workflows)
7. [The 16 underwriting scenarios](#7-the-16-underwriting-scenarios)
8. [Insurance products and their rules](#8-insurance-products-and-their-rules)
9. [Architecture](#9-architecture)
10. [Where AI is used, and where it is not](#10-where-ai-is-used-and-where-it-is-not)
11. [Security and privacy](#11-security-and-privacy)
12. [File guide](#12-file-guide)
13. [Changing the rules](#13-changing-the-rules)
14. [Testing and quality](#14-testing-and-quality)
15. [Scope](#15-scope)
16. [Limitations](#16-limitations)
17. [Glossary](#17-glossary)

---

## 1. The idea in plain words

When someone applies for insurance, a team has to check the application before it can be accepted. They ask questions such as:

- Is anything missing?
- Does the ID match the name on the form?
- Is the car or house described correctly?
- Has the same application been sent twice?
- Does a more senior person need to look at it?

Today these checks are often done by hand. This application does them step by step, shows **why** each step gave its result, and leaves the final decision to a person.

**Every case goes through up to 16 checks.** A very clean case passes the first one (the fast-track gate) and finishes there. Other cases go through the rest, and every problem found is flagged along the way.

Three principles guide everything:

| Principle | What it means |
|---|---|
| **Rules decide** | Fixed, written rules produce every result. The same facts always give the same answer. |
| **AI explains** | AI may summarise and answer questions. It can never change a result or a decision. |
| **People approve** | Only a person with enough authority can approve or decline. The system never declines by itself. |

---

## 2. Current status

| Item | State |
|---|---|
| Application | Working, runs on your own Windows computer |
| Data | 104 made-up applications, 31 made-up claims, 30 knowledge documents |
| AI language model (Gemini) | Works once you add your own free key to `.env` (`gemini-3.5-flash-lite`). Without a key the app runs in "local mode" |
| Business rules | Invented for demonstration |
| Real company systems | Not connected |
| Ready for real use? | **No.** It is a demonstration prototype |

**Local mode** means: all checks, uploads, scan reading, claims, approvals and audit work fully. Assistant answers and summaries are built from looked-up records, quoted text and fixed templates instead of being written by AI, and general questions cannot be answered.

---

## 3. Start the application

You need **Python 3.12** and **Node.js 20 or later**. Full instructions are in [SETUP.md](SETUP.md).

**Easiest:** double-click **`setup.bat`** once, then **`run.bat`** whenever you want the app, and **`stop.bat`** to stop it.

**Or** open PowerShell in the project folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

The first start installs everything and takes a few minutes. Then open **http://localhost:8000** and click a demo account.

| To | Command |
|---|---|
| Start | `powershell -ExecutionPolicy Bypass -File .\start.ps1` |
| Open the app window again | `powershell -ExecutionPolicy Bypass -File .\open-app.ps1` |
| Stop | `powershell -ExecutionPolicy Bypass -File .\stop.ps1` |
| Start with a fresh database | `powershell -ExecutionPolicy Bypass -File .\start.ps1 -Reset` |

---

## 4. What you can do

### Screens (left-hand menu)

| Screen | What you see and do |
|---|---|
| **Sign in** | Choose a person. Each has a different level of authority. |
| **Assistant** | A full-screen chat, like the well-known AI chat apps. See below. |
| **Overview** | Six headline figures, where applications end up, which checks hold files back, evidence deadlines, AI status and recent activity. **Check all waiting files** evaluates every unprocessed application at once. |
| **Applications** | Search and filter by product, status, priority, date or scenario result. Create a new application. |
| **Review desk** | Files needing a person, decisions waiting for a second approver, evidence requests with due dates, and risks and handovers from the processing team. |
| **Claims** | Claim files, missing paperwork, document upload, summaries and claim questions. |
| **Knowledge** | Ask a single insurance question with sources, and browse the knowledge library. |
| **Rules** | The live rules in readable form, authority settings, and a check that the documents match the rules. |
| **Audit log** | Who did what and when, with a **Verify chain** button that detects tampering. |

Also on every screen: **Demo guide** (seven ready-made walkthroughs), **Search** (Ctrl+K), **Dark appearance**, **Colours** (Noir, Professional or Pastel) and **Switch person**. **Reset demo data** appears for the supervisor and admin.

### The assistant

Open **Assistant** from the menu, or **Ask the assistant about this case** on any application or claim. It is meant to sit on a second screen.

**The 16-step checklist** (right-hand panel):

| You can | Details |
|---|---|
| Start a checklist for any case number | Including cases that exist only in your own underwriting system |
| Tick each step | Checked and fine, doubt, waiting for information, or risk; step 1 can also be "passed on the fast track" |
| See what is left | Progress, the next step, and a warning if you try to hand over with steps unchecked |
| Ask how to do a step | One click; the answer comes from the step playbook and the live rule files |
| Flag a risk | With a reason; it appears for the underwriter and in the audit log |
| Send to the underwriter | With a summary of risks, doubts, missing information and unchecked steps |

The underwriter sees these on **Review desk > From the processing team**.

**Needs attention today.** When the assistant opens, a board shows what is waiting for you: for the processing team, unfinished checklists, overdue and soon-due information requests, high priority files and unchecked applications; for an underwriter, items sent by the team and decisions waiting for a second approval. It is calculated from this app's own records. Click a card, or ask "What needs attention today?".

You can also just ask: "What are the 16 steps?", "I am stuck on step 7", "The name on the ID does not match", "What did I forget?". If the guidance does not cover a question, the assistant is told to say so and send you to a senior underwriter.

| You can | Details |
|---|---|
| Chat naturally | Follow-up questions, replies written word by word, Stop, write again, edit and resend, copy, rate |
| Keep your chats | History per person, with search, rename, pin and delete. Nobody else can see them |
| Ask about live records | Name an application or claim (or an applicant), or ask for lists and today's workload. Read-only |
| Check the sources | Numbered citations open a panel showing exactly what the reply was based on |
| Ask anything general | Explanations, drafting, calculations (needs Gemini; marked as not company policy) |
| Attach files | PDF, Word, text, JSON and pictures; made-up files only |
| Request evidence | Ask it to chase missing items and it offers a card. Nothing is recorded until you confirm |

Records are looked up by the application itself before the AI is asked, so a question normally uses one AI request. Pictures are sent to Google as they are (text is masked first, pictures cannot be); set `CHAT_SEND_IMAGES=false` to send only the text read from them.

### Inside one application

| Tab | Purpose |
|---|---|
| **Checks** | Run the 16 checks and watch each one fill in. Choose a check to see the rule, the information used and the reason. |
| **The file** | Applicant details, application data, a case summary, and correction of a field with a reason. |
| **Documents** | Upload documents, see what was read from them, and accept, correct or reject each value. |
| **What-if** | Change values (for example the cover amount) and see how the result would change. Nothing is saved. |
| **Duplicates** | Appears only when needed. Shows two similar applications side by side. |
| **Ask** | A single question about this particular case. |
| **Review & history** | Request information, approve, decline, add notes, draft a review note, and see all past runs. |

**Verify reproducibility** re-runs a past result from its saved inputs and rules to prove it gives the same answer.

### Seven ready-made demonstrations

| # | Case | Shows |
|---|---|---|
| 1 | `APP-DEMO-01` | Fast-track pass: stops after the first check |
| 2 | `APP-DEMO-02` | All 16 checks, plus the what-if tool |
| 3 | `APP-DEMO-03` | A missing document, then upload of a scanned copy |
| 4 | `APP-DEMO-04` | A document that disagrees with the application |
| 5 | `CLM-DEMO-05` | Claim documents summarised and checked |
| 6 | Knowledge screen | An answer with sources, and a refusal of an unrelated question |
| 7 | Assistant | The processing team's day: needs attention, checklist, step help, risk flag, handover. Show this first |

The step-by-step script is in [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md).

---

## 5. Who can do what

| Person | Authority level | Can do |
|---|---|---|
| **Priya Processor** | none | Create and run applications, upload documents, correct values, request information, work on claims |
| **Uma Underwriter** | 1 | All of the above, plus approve clean files, and *propose* a decline or override |
| **Sam Senior Underwriter** | 2 | Also approve files that were referred for review |
| **Sasha Supervisor** | 3 | Also give the **second approval**, reopen decided files, reset demo data |
| **Alex Admin** | none | Reopen files and reset demo data; cannot approve anything |

Demo password for all accounts (if you do not use the one-click buttons): `Synthetic-Demo-2026`.

---

## 6. How it works: the workflows

### 6.1 How one application is checked

```
  Application + documents
            |
            v
  +-------------------------------+
  | Prepare the facts             |   Anything missing? Expired? Unreadable?
  | (done by code, not by AI)     |   Does it match the documents? A duplicate?
  +-------------------------------+
            |
            v
  S01 Fast-track gate ---- all conditions met ----> FAST-TRACK PASS (stop here)
            |                                        Checks 2-16 marked "skipped"
            | not met (this is NOT a bad mark)
            v
  S02 -> S03 -> S04 -> ... -> S14        each check records its result
            |                            and the next one runs, so every
            v                            problem is found in one pass
  S15 Referral and authority routing
            |
            v
  S16 Final file readiness
            |
            v
  Final result
```

One exception: if S04 finds the applicant is not eligible for the product, it jumps straight to S15, and a human must review before any decline.

### 6.2 Possible results of each check

| Result | Meaning |
|---|---|
| **PASS** | The check was satisfied |
| **FAIL** | A rule was not met. It goes to a person; it never declines automatically |
| **REFER** | A person needs to look at this |
| **PENDING EVIDENCE** | Something is missing or unreadable. **This is not a bad mark** |
| **NOT APPLICABLE** | The check does not apply to this product |
| **SKIPPED** | The run ended early |
| **NOT REACHED** | The run jumped over this check |

### 6.3 The final result

```
  Any FAIL?              ---> HUMAN DECLINE REVIEW   (a person decides)
  else any REFER?        ---> HUMAN REVIEW
  else anything pending? ---> AWAITING EVIDENCE
  else                   ---> READY FOR UNDERWRITER
  (S01 satisfied         ---> SIMULATED FAST-TRACK PASS)
```

### 6.4 Making a decision

```
  Final result
        |
        +-- Fast track / Ready    ----> Level 1 may approve ---------------> Decided
        |
        +-- Human review ------------> Level 2 may approve ---------------> Decided
        |
        +-- Decline review or         Person A proposes   Person B (level 3)
            awaiting evidence, or     with a reason  -->  approves or      -> Decided
            ANY decline                                   rejects             or returned
```

Rules of two-person approval: the same person can never do both steps, and a waiting proposal is cancelled if the file changes.

### 6.5 Missing information

```
  Missing item found -> "Request information" -> draft letter (never actually sent)
        -> 14-day clock:  On track -> Reminder due (day 7) -> Overdue
        -> Document uploaded -> run the checks again -> request closes when complete
```

Earlier results are kept; a new run is added beside them.

### 6.6 What happens to an uploaded document

```
  Upload -> check type and size -> scan for malware -> read the text
                                                      (scans and photos: on-device OCR)
        -> pick out "Field: value" pairs -> refuse if it looks like real personal data
        -> a person can accept, correct or reject each value
```

### 6.7 Claims

```
  Claim recorded -> documents uploaded -> check what is required for this claim type
        -> compare dates and names across documents -> summary
        -> status: Awaiting documents / Needs review / Ready for adjuster
        -> a human adjuster decides coverage and payment (never this application)
```

Claim types: auto collision, auto theft, water damage, wind or hail, fire, renters theft, tenant-caused damage, life (death) claim.

### 6.8 Chatting with the assistant

```
  Your message -> which case, claim, list or file is it about?   (looked up by code, read-only)
              -> search approved guidance
              -> Gemini writes the reply from those numbered sources (or from general knowledge)
              -> citation numbers that point at nothing are removed
              -> if Gemini is unavailable: an offline answer from the same sources
```

### 6.9 Asking a single question on the Knowledge screen

```
  Question -> search approved, current documents (plus this case's facts)
        -> enough evidence?  no  -> "The knowledge base does not contain enough information"
                             yes -> answer (Gemini if connected, otherwise quoted passages)
        -> every citation is checked against what was actually found
```

---

## 7. The 16 underwriting scenarios

All are illustrative.

| Check | Scenario | The question it asks |
|---|---|---|
| S01 | Fast-track eligibility gate | Is this file clean and simple enough to finish now? |
| S02 | Application completeness | Are all required fields filled in? |
| S03 | Applicant identity consistency | Do name and birth date match the ID document? |
| S04 | Product eligibility and selection | Is this product allowed for this case? |
| S05 | Territory and jurisdiction | Is the location given, and in the operating area? |
| S06 | Insured asset or exposure | Is the car, property or policy described properly? |
| S07 | Ownership and insurable interest | Is there proof the applicant has a stake in it? |
| S08 | Coverage selection consistency | Do the chosen covers make sense together? |
| S09 | Prior insurance disclosure | Was previous insurance declared? |
| S10 | Prior loss and claims disclosure | Were past claims declared? (not used for life) |
| S11 | Risk information completeness | Are the risk questions answered? |
| S12 | Supporting document validation | Are documents present, readable, in date and signed? |
| S13 | Duplicate application detection | Has this been submitted before? |
| S14 | Cross-field contradiction detection | Do the documents disagree with the form? |
| S15 | Referral and authority routing | Does someone more senior need to see it? |
| S16 | Final underwriting file readiness | Is the file ready for an underwriter? |

---

## 8. Insurance products and their rules

Five products. Fast track also requires a complete, consistent file with no duplicates and no referral triggers.

| Product | Fast track needs | Referred to a person when | Not eligible | Required documents |
|---|---|---|---|---|
| **Auto** | Value up to 60,000; 12+ months prior cover; no at-fault claims; personal use | Value over 100,000, or 3+ claims | Commercial use | Driver licence, vehicle registration |
| **Homeowners** | Dwelling up to 750,000; roof up to 15 years; no claims in 5 years | Dwelling over 1,000,000, or roof over 25 years | — | ID, deed or purchase agreement, inspection report |
| **Renters** | Belongings up to 40,000; no claims in 5 years | Belongings over 75,000 | — | ID, lease |
| **Landlord** | Up to 2 units; dwelling up to 600,000; no claims in 5 years | 3–4 units, or 3+ claims | More than 4 units | ID, deed, sample rental lease |
| **Life** | Term plan up to 250,000; not replacing a policy | Cover over 1,000,000 | Plan other than term or whole life | ID, signed application form (plus a physician statement over 1,000,000) |

Operating area in this demonstration: TX, VA, FL, CO, AZ, GA, NC.

---

## 9. Architecture

### 9.1 The big picture

```
  +-----------------------------------------------------------------------+
  |  YOUR BROWSER           The screens you click (React)                 |
  +-----------------------------------------------------------------------+
                                   |  requests over your own computer only
                                   v
  +-----------------------------------------------------------------------+
  |  APPLICATION SERVER     (Python, FastAPI)  http://localhost:8000      |
  |                                                                       |
  |   Sign-in and permissions        Request checks and rate limits       |
  |  ---------------------------------------------------------------      |
  |   Underwriting     Claims       Documents      Knowledge     AI       |
  |   rules engine     checks       reading+OCR    search        service  |
  |  ---------------------------------------------------------------      |
  |   Approvals    Evidence deadlines    Background jobs    Audit trail   |
  +-----------------------------------------------------------------------+
        |                 |                   |                   |
        v                 v                   v                   v
   Database          Rule files         Knowledge files     Google Gemini
   (SQLite, or       (YAML)             (Markdown)          (optional, only
    PostgreSQL)                                              if a key is added)
```

### 9.2 In plain words

| Part | Everyday comparison | What it does |
|---|---|---|
| Browser screens | The shop counter | Where people work |
| Application server | The back office | Does all the checking and enforces who may do what |
| Rules engine | The rulebook and a strict clerk | Applies written rules the same way every time |
| Database | The filing cabinet | Keeps cases, results, decisions and history |
| Knowledge search | The librarian | Finds the right paragraph and says where it came from |
| AI service | An assistant who drafts | Writes summaries; cannot sign anything |
| Audit trail | A bound logbook | Each entry is linked to the one before, so changes show |

### 9.3 Design decisions that matter

- **Rules live in files, not in program code.** Approved company rules can replace the invented ones.
- **Facts are checked first.** Fast track can never skip duplicate or contradiction detection.
- **Every run remembers its inputs and rule version**, so it can be replayed later.
- **The rules engine contains no AI** and no database access.
- **Everything works without AI**, so a demonstration never depends on an internet service.

### 9.4 Technology used

| Area | Technology |
|---|---|
| Screens | React 18, TypeScript, Vite 5, hand-written CSS, self-hosted fonts |
| Server | Python 3.12, FastAPI, Pydantic |
| Database | SQLAlchemy, Alembic, SQLite by default, PostgreSQL optional |
| Search | SQLite full-text search; optional local "meaning" search (fastembed) |
| Documents | pypdf, pypdfium2, python-docx, Pillow, Windows built-in OCR |
| AI | Google `google-genai` library (optional) |
| Tests | pytest |

Deliberately **not** used: Docker, Redis, Celery, LangGraph, AI agents, graph databases. Reasons are in the [architecture review](docs/ARCHITECTURE_REVIEW.md).

---

## 10. Where AI is used, and where it is not

| Task | Without a Gemini key | With a Gemini key |
|---|---|---|
| Rules, results, statuses, approvals | Code | Code (unchanged) |
| Missing items, duplicates, contradictions | Code | Code (unchanged) |
| Reading documents and scans | Code and Windows OCR | Same, plus an optional AI cross-check |
| Assistant chat | Looked-up records and quoted passages | Conversation, general questions, drafting, reading pictures |
| Knowledge screen answers | Quoted passages with sources | Written answer with checked sources |
| Case and claim summaries, review notes | Fixed templates | Written by AI |
| Plain-English explanation of a result | Template | Written by AI |

**To add a key:** create one at https://aistudio.google.com/apikey in a Google project with billing turned off, put it after `GEMINI_API_KEY_1=` in `.env`, and restart. Then run `scripts\check_gemini.py` to test it. Requests are queued 4.5 seconds apart, capped at 400 a day, and one question uses at most two. If the main model is overloaded, `gemini-3.1-flash-lite` is tried (details in [SETUP.md](SETUP.md)). Never put a key in chat, email or source control.

Up to five keys are supported. Google counts usage **per project, not per key**, and the application respects that.

---

## 11. Security and privacy

| Protection | What it does |
|---|---|
| Synthetic-only mode | The app refuses to start if real data is enabled |
| Sign-in | Passwords stored scrambled (hashed); account locks after repeated failures |
| Permissions | Checked on the server, not just hidden on screen |
| Two-person approval | For every decline and override |
| Upload checks | File type, size, content, malware scan (Microsoft Defender) |
| Personal-data screen | Refuses text that looks like real ID or card numbers; masks contact details before AI calls |
| Hostile documents | Text that tries to give instructions to the AI is treated as data and flagged |
| Local only | The server accepts connections from your own computer |
| Audit trail | Tamper-evident; archived before a demo reset |
| Retention | Old raw AI output and usage logs are cleared automatically |

This is suitable for a demonstration, **not** for production.

---

## 12. File guide

### Top level

| File | Description |
|---|---|
| `README.md` | This document |
| `SETUP.md` | Installing, running, configuring and troubleshooting |
| `setup.bat` | Double-click once: installs everything |
| `run.bat` | Double-click to start the app |
| `stop.bat` | Double-click to stop it |
| `start.ps1` | The script behind them: installs if needed, builds the screens, starts the app, opens it |
| `stop.ps1` | Stops the app |
| `open-app.ps1` | Opens the running app in a clean browser window |
| `.env` | Your private settings and API keys. Never share this file |
| `.env.example` | Blank template for `.env`, with explanations |
| `.gitignore` | Lists files that must not go into source control |

### Rules: `configuration/`

| File | Description |
|---|---|
| `scenarios/underwriting_workflow.yaml` | The 16 scenarios, their rules, routing and early stop |
| `products/auto.yaml` | Fields, documents, checks and limits for auto |
| `products/homeowners.yaml` | The same for homeowners |
| `products/renters.yaml` | The same for renters |
| `products/landlord.yaml` | The same for landlord |
| `products/life.yaml` | The same for life |
| `claims/requirements.yaml` | Required documents and information per claim type |
| `governance.yaml` | Authority levels, two-person approval, evidence deadlines, retention |

### Server: `backend/app/`

| File | Description |
|---|---|
| `main.py` | Starts the server, applies web protections, serves the screens |
| `core/config.py` | Reads all settings |
| `db/session.py` | Database connection and upgrades |
| `models/__init__.py` | Definition of every database table |
| `schemas/api.py` | Rules for what the server accepts as input, and reason codes |
| `api/auth.py` | Sign in and sign out |
| `api/deps.py` | Who is signed in, permission checks, rate limits |
| `api/applications.py` | Applications, documents, runs, reviews, approvals, evidence |
| `api/claims.py` | Claim actions |
| `api/platform.py` | Overview figures, single questions, knowledge, rules, jobs, audit, reset |
| `api/chat.py` | Assistant chats, streamed replies, attachments, stop and feedback |
| `api/guide.py` | Step list, checklists, risk flags and handover |
| `services/chat/steps.py` | Explains any of the 16 steps from the playbook and the rule files |
| `services/chat/worksheets.py` | What a checklist says is done, left and next |
| `services/chat/attention.py` | What needs attention today; the place to connect real systems |
| `services/chat/context.py` | Looks up the cases, lists, files and guidance a message is about |
| `services/chat/engine.py` | Writes one reply, with offline fallback, and saves it |
| `api/serializers.py` | Turns stored records into data for the screens |
| `services/rules/conditions.py` | The small, safe language rules are written in |
| `services/rules/config_schema.py` | Checks the rule files are valid |
| `services/rules/registry.py` | Loads the rule files |
| `services/rules/facts.py` | Works out facts: missing items, mismatches, duplicates, expiry |
| `services/rules/engine.py` | Runs the 16 scenarios in order |
| `services/underwriting/service.py` | Runs, saves and replays evaluations |
| `services/underwriting/analysis.py` | What-if simulator and duplicate comparison |
| `services/claims/service.py` | Claim completeness and consistency checks |
| `services/governance.py` | Authority, two-person approval, evidence deadlines |
| `services/auth.py` | Passwords and sessions |
| `services/audit.py` | The linked audit trail, its verification and archive |
| `services/jobs.py` | Background tasks such as batch evaluation |
| `services/retention.py` | Clears old technical data |
| `services/documents/parser.py` | Reads uploaded files |
| `services/documents/ocr.py` | Reads text from images using Windows |
| `services/documents/intake.py` | Saves documents and extracted values |
| `services/documents/scan.py` | Malware scan |
| `services/knowledge/ingest.py` | Loads knowledge documents and splits them into passages |
| `services/knowledge/retriever.py` | Searches passages and decides if evidence is sufficient |
| `services/knowledge/vectors.py` | "Search by meaning", on this computer |
| `services/knowledge/synonyms.py` | Everyday words and the insurance words for them |
| `services/knowledge/consistency.py` | Checks documents still state the rule limits |
| `services/ai/service.py` | Manages AI requests, caching, checking and fallback |
| `services/ai/tasks.py` | Each AI job: answers, summaries, explanations, notes |
| `services/ai/gemini.py` | Talks to Google Gemini, using the default model `gemini-3.5-flash-lite` |
| `services/ai/keys.py` | Manages up to five keys and quota cool-downs |
| `services/ai/safety.py` | Masks personal data and neutralises hostile text |
| `services/integrations/adapters.py` | Stand-in for email; nothing is sent |
| `services/synthetic/generator.py` | Creates the made-up applicants, claims and documents |
| `services/synthetic/seed.py` | Fills or resets the demo database |
| `services/synthetic/adapters.py` | Lets tests use made-up cases without a database |

Files named `__init__.py` elsewhere are empty markers that Python needs.

### Server support: `backend/`

| File | Description |
|---|---|
| `requirements.txt` | Python packages needed to run |
| `requirements-dev.txt` | Extra packages to test on PostgreSQL |
| `pytest.ini` | Test settings |
| `alembic.ini` | Database upgrade tool settings |
| `migrations/env.py` | Connects the upgrade tool to the database |
| `migrations/script.py.mako` | Template for new upgrade scripts |
| `migrations/versions/0001_baseline.py` | Creates the first version of the database |
| `migrations/versions/0002_assistant_chat.py` | Adds the assistant's chat tables |
| `migrations/versions/0003_step_checklists_and_flags.py` | Adds checklists and risk flags |

### Tests: `backend/tests/`

| File | What it proves |
|---|---|
| `__init__.py`, `conftest.py` | Test setup with a throw-away database and no internet AI |
| `test_engine.py` | Scenario results, routing, early stop, all synthetic cases |
| `test_documents.py` | File reading and rejection of bad files |
| `test_api.py` | Application actions from end to end |
| `test_features.py` | Sign-in, approvals, OCR, jobs, audit, security |
| `test_rag.py` | Knowledge search quality |
| `test_ai_manager.py` | Keys, quota limits, retries and fallback |
| `test_gemini_sdk.py` | The real Google library against a local stand-in server |
| `test_chat.py` | Assistant: privacy, lookups, streaming, stop, attachments, confirmations |
| `test_guide.py` | Step answers match the rules; checklists, flags and handover |

### Screens: `frontend/`

| File | Description |
|---|---|
| `index.html` | The page, with a message shown if the app cannot run |
| `package.json`, `package-lock.json` | Screen packages and exact versions |
| `vite.config.ts`, `tsconfig.json` | Build settings |
| `src/main.tsx` | App frame, menu, sign-in state, theme |
| `src/api.ts` | Talks to the server |
| `src/pages/SignIn.tsx` | Sign-in screen |
| `src/pages/Dashboard.tsx` | Overview figures and charts |
| `src/pages/Applications.tsx` | Application list and creation |
| `src/pages/ApplicationDetail.tsx` | One case and all its tabs |
| `src/pages/ReviewDesk.tsx` | Review, approval and evidence queues |
| `src/pages/Claims.tsx` | Claim list and claim file |
| `src/pages/Knowledge.tsx` | Single questions and library |
| `src/pages/Assistant.tsx` | The full-screen chat |
| `src/components/assistant/MessageView.tsx` | One chat message, its tools and confirmation card |
| `src/components/assistant/Checklist.tsx` | The 16-step checklist panel |
| `src/components/assistant/chat.ts` | Reads the reply as it is streamed |
| `src/components/assistant/Icon.tsx` | The chat's line icons |
| `src/styles/assistant.css` | The chat's look |
| `src/pages/Network.tsx` | Live rules view |
| `src/pages/Audit.tsx` | Audit log |
| `src/components/CheckRegister.tsx` | The register of 16 checks and its animation |
| `src/components/Timeline.tsx` | Check-by-check list |
| `src/components/Charts.tsx` | Overview charts |
| `src/components/shared.tsx` | Single questions, upload, documents, summaries, review forms |
| `src/components/Overlays.tsx` | Quick jump and demo guide |
| `src/components/ui.tsx` | Small building blocks: labels, tabs, counters |
| `src/styles/motion.css` | Animations |
| `src/styles/professional.css` | The restrained "Professional" look |
| `src/styles/theme.css` | Colours, fonts, dark mode, animations |
| `src/styles/app.css` | Layout and component styling |

### Knowledge: `knowledge_base/`

| File(s) | Description |
|---|---|
| `products/<product>/<product>_product_guide.md` | What each product covers (auto, homeowners, renters, landlord, life) |
| `products/<product>/<product>_document_requirements.md` | Documents needed per product |
| `products/<product>/<product>_faq.md` | Common questions per product |
| `products/renters/renters_product_guide_v1_0.md` | An old, replaced version, kept to show it is ignored |
| `underwriting/underwriting_workflow_overview.md` | How the workflow behaves |
| `underwriting/scenario_catalogue.md` | Each of the 16 scenarios explained |
| `underwriting/step_playbook.md` | How to do each step, in plain words. Edit this to teach the assistant |
| `underwriting/fast_track_guidelines.md` | Fast-track conditions |
| `underwriting/referral_and_authority_guidelines.md` | Referrals, authority and two-person approval |
| `underwriting/evidence_and_pending_sop.md` | Handling missing information |
| `claims/claims_process_overview.md` | How a claim progresses |
| `claims/auto_claims_guide.md`, `property_claims_guide.md`, `renters_claims_guide.md`, `landlord_claims_guide.md`, `life_claims_guide.md` | Claim guidance per area |
| `glossary/insurance_glossary.md` | Insurance terms |
| `public/general_insurance_concepts.md` | General industry ideas, not company-specific |
| `synthetic/demo_business_assumptions.md` | Everything that was assumed or invented |

### Documents, scripts and sample data

| File | Description |
|---|---|
| `docs/ARCHITECTURE_REVIEW.md` | Critical review of the original specification and what changed |
| `docs/REVISED_MASTER_PROMPT.md` | Revised specification and acceptance criteria |
| `docs/DEMO_GUIDE.md` | Presentation script |
| `docs/EVALUATION_REPORT.md` | Measured accuracy on made-up data, including failures |
| `scripts/evaluate.py` | Produces the evaluation report |
| `scripts/download_models.py` | Downloads the optional search model |
| `scripts/check_gemini.py` | Tests the live Gemini connection with three small requests |
| `synthetic_data/documents/demo03_missing_evidence/` | Lease as text and as a scanned image, for demo 3 |
| `synthetic_data/documents/demo05_claim/` | Estimate and photo description, for demo 5 |
| `synthetic_data/documents/security_test/` | A deliberately hostile document |
| `synthetic_data/expected_results/` | Expected outcomes and test questions |

### Created on your computer (not part of the source)

| Folder | Contents |
|---|---|
| `data/` | Database, uploaded files, search index, audit archives, browser window profile |
| `logs/` | Server log, useful when something goes wrong |
| `backups/` | Copy of the first version of the project |
| `backend/.venv/`, `frontend/node_modules/` | Installed packages |
| `frontend/dist/` | The built screens |

---

## 13. Changing the rules

| To change | Edit |
|---|---|
| Scenarios, results, routing, early stop | `configuration/scenarios/underwriting_workflow.yaml` |
| Limits and required fields per product | `configuration/products/*.yaml` |
| Who may approve, evidence deadlines | `configuration/governance.yaml` |
| Claim requirements | `configuration/claims/requirements.yaml` |
| What the assistant knows | `knowledge_base/**/*.md` |

Restart after editing. An invalid file stops start-up with a message saying what is wrong. Use **Reset demo data** to reload knowledge documents.

When a limit changes, update the product file, the workflow file (fast-track limits live there) **and** the knowledge documents. The **Rules** page flags a limit the documents no longer mention; it cannot judge whether the wording is right. A completely new kind of check needs programming in `backend/app/services/rules/facts.py`.

---

## 14. Testing and quality

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Test
.\backend\.venv\Scripts\python.exe scripts\evaluate.py
```

**Checked on Windows 11 (2026-11-29):**
- 142 automated tests, on SQLite and on PostgreSQL 16.
- A fresh installation from a copy of the project (about 5 minutes; 141 tests passed, 1 skipped, screens built).
- All the demonstrations and the processing team walkthrough in Edge, on that fresh copy without an AI key.
- Questions an untrained team member would ask, and every AI feature, against Google's real service.
- Screens in Edge, in light, dark and phone width, with automated accessibility checks. The Professional look: sign-in, overview, a case and the assistant, light and dark.
- In the assistant: follow-ups, pictures, scanned PDF, Word file, drag and drop, pasting, stop, edit and resend, delete, and confirming an evidence request.

**Not checked:**
- The backup model and the "waiting for quota" message against the real service (tested against a local stand-in).
- `open-app.ps1` and the automatic window opening have only been checked for syntax.
- Stopping with Ctrl+C (`stop.ps1` is checked).
- Firefox, Safari, screen readers, a second computer, many users at once.

**Known issue:** on the original computer, one everyday Chrome profile showed only the loading message while a clean window worked. The cause was not confirmed; an extension or low memory is likely. Use `open-app.ps1`.

Accuracy figures are in [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md). They describe made-up data only and say nothing about real-world accuracy.

---

## 15. Scope

### Included
- Underwriting file preparation for five products, with 16 configurable scenarios
- Fast track, conditional routing, replay of past results, what-if testing
- Document upload, scan reading, extraction review, duplicate detection
- Claim paperwork checks and summaries
- A chat assistant with history, attachments, record lookups and sources
- A 16-step guide, checklists, risk flags and handover for the processing team
- Search that combines keywords with meaning, running on your own computer
- Authority levels, two-person approval, evidence deadlines, audit trail

### Not included
- Pricing, premium calculation, quoting or issuing policies
- Deciding claim coverage or payment
- Real underwriting rules, real customer data
- Outside data services (driving records, claim history databases, medical records)
- Real email, Teams, SharePoint or policy-system connections
- Company single sign-on, production hosting

### Suggested next steps
1. Show stakeholders the demonstration.
2. Obtain the real scenarios, decision tables, authority levels and process volumes.
3. Replace the invented configuration and knowledge with approved material.
4. Complete security, privacy and model-risk review before any real data is used.
5. Add company sign-on, real integrations and an approved enterprise AI service.

---

## 16. Limitations

- All rules are invented.
- Sign-in is local. With one-click accounts on, anyone at the computer can choose any person.
- Data is not encrypted on disk. The audit trail detects changes but cannot prevent them.
- Scan reading needs a human check and does not verify signatures, handwriting or authenticity.
- The assistant can be wrong, miss an answer, or fail to work out which case a vague follow-up means. Name the case to be sure.
- The assistant looks up records it recognises in your wording; it cannot run arbitrary searches over the database.
- If less than about 350 MB of memory is free at start-up, guidance search falls back to keywords only.
- The "second look" check finds only differences between documents unless Gemini is connected.
- Personal-data masking is a simple pattern check, not a privacy guarantee.
- Letters and emails are drafts only.
- No security review or penetration test has been carried out.

---

## 17. Glossary

| Term | Meaning |
|---|---|
| **Underwriting** | Deciding whether, and on what terms, to insure someone |
| **Claim** | A request for payment after something has gone wrong |
| **Premium** | The price of insurance |
| **Coverage** | What the policy protects against |
| **Applicant** | The person asking for insurance |
| **Referral** | Passing a case to someone with more authority |
| **Override** | Approving despite a problem the checks found |
| **Insurable interest** | Having something to lose if the insured item is damaged |
| **BPS** | Business Process Services: a team that handles operational work for a company |
| **API key** | A private password that lets software use an online service |
| **LLM** | Large language model: the kind of AI that writes text, such as Gemini |
| **OCR** | Reading text from a picture or scan |
| **Synthetic data** | Invented data that looks realistic |
| **YAML / Markdown** | Simple text file formats for settings and documents |
