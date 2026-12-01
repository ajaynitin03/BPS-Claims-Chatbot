# KC Trainer and Assistant

> **SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.** Never load real data into this prototype.

Teaches trainees and employees the correct way to process an underwriting work item, using **Knowledge Center (KC) articles as the only source of truth**. There are no SOPs: the simulator, the Confluence viewer and the assistant all read the same KC file.

| Part | For | What it does |
|---|---|---|
| **Simulator** | Trainees (and supervisors) | A split screen, like the real desk: a simulated **EWL** on the left, **Confluence** (KC search and articles) on the right. The trainee processes a work item; every action is checked against the KC step it belongs to, and the attempt is scored pass or fail. |
| **Assistant** | Everyone | A chatbot that answers only from the KC, cites the step it used, and says "That isn't covered in the KCs I have" instead of guessing. |
| **Knowledge Center** | Everyone | Lists the KC articles and shows their steps. |
| **Audit log** | Everyone except trainees | A tamper-evident record of what happened. |

Setup and Windows instructions are in [SETUP.md](SETUP.md).

## The simulator

Five scenarios for the demo KC (`KC-VPP-NAR-001`, VPP Non Automatic Renewal): clean renewal, Member Number mismatch, no active policy, policy address mismatch, system error during renewal.

Three modes:

| Mode | Callouts on the screen | Feedback while working |
|---|---|---|
| **Guided** | Yes | Next-step hint and an explanation after each action |
| **Practice** | No | Only "re-read KC step N" when something is wrong |
| **Test** | No | None. The score is shown at the end |

**Scoring** (set in `configuration/simulator/vpp_nar.yaml`, no code needed): every expected action has a weight and points to KC step numbers. Fields earn partial credit; ODOC notes are matched approximately. Doing something outside the process costs 2 points (capped at 20). The pass mark is 80. A **critical** step done wrongly or skipped fails the attempt whatever the score. The answer key never leaves the server.

Trainees see only their own attempts. Supervisors and admins see everyone's.

**Every attempt gets new data.** Member, address, case, fire department and the rest are drawn from a seed stored with the attempt, so a reload shows the same case and "Same case, guided" on the result page replays it. The worklist contains look-alike cases (case numbers one digit apart, the same member assigned to someone else). Seven scenarios include two mixed ones. Each has a target time, shown on a timer.

**Learning path.** Guided, then Practice, then Test, per scenario. Passing every scenario in Test marks a trainee *Ready for live work*. **Quick drills** ask "what comes next" and "what do you do when…" questions built from the KC, starting with the steps the trainee misses most. After an attempt, **Replay** lists every action next to what the KC expects.

**Supervisors** get a **Team** page: pass rate, average score and time per scenario, the KC steps people miss most, progress per trainee, assignments with due dates, a CSV export, and the list of questions the assistant could not answer from the KCs (the articles to write next).

**The assistant** checks its own answers: a reply that names a KC step it was not shown is replaced by the KC text itself. "I'm on a step" walks through an article with Back and Next and one-click questions about the current step.

**Adding or updating a KC** (Knowledge Center page, supervisors): paste or choose a `.kc.yaml` or `.md` file (a Word file becomes a Markdown draft), press Check, then Save. A KC the simulator uses is refused if its steps no longer match the answer key. The previous version is kept under `data/kc_versions`, and the article page compares versions step by step.

## How the KC drives everything

```
knowledge_base/kc/*.kc.yaml        one article: steps, IF/THEN branches, and the screen callouts
        │
        ├── configuration/simulator/vpp_nar.yaml   answer key: references KC step numbers only
        ├── Confluence viewer (right-hand side of the simulator)
        └── assistant: each step and screen becomes a passage the chatbot can cite
```

At startup the answer key is checked against the KC: every KC step must be covered and every step the key mentions must exist. A change to the KC that breaks the key stops the app from starting, and a test enforces the same.

Three **placeholder** KCs (`placeholder: true`) exist so the Confluence search has more than one article to choose from. They are stored but never used in answers.

### Adding or changing a KC

1. Add or edit a `*.kc.yaml` in `knowledge_base/kc/` (copy `vpp_nar_renewal.kc.yaml`). Keep the step text word for word.
2. Add the answer key and scenarios for it in `configuration/simulator/`.
3. Start the app. It reloads changed KCs by itself. `python -m pytest` checks the coverage rule and the assistant's retrieval.

YAML note: unquoted `no` and `yes` become booleans. Quote them.

## The assistant

- Answers come from numbered KC sources and cite them as `[1]`. The step number is named every time.
- "What do I do in step 14?", "steps 5 to 7", and follow-ups such as "what is next?" are understood.
- Search combines keywords, a synonym list for everyday wording and (optionally) a local meaning model.
- With a Gemini key it writes plain-language answers; **without a key it still works offline** and shows the matching KC steps.
- Files and pictures can be attached. Text is screened and redacted before it reaches Google. Pictures are sent as they are.
- It cannot change records; the person does the work in EWL.

## Who can do what

| Account | Simulator | Assistant, Knowledge | Audit log |
|---|---|---|---|
| Tara Trainee (`trainee.demo`) | Own attempts | Yes | No |
| Priya Processor, Uma Underwriter, Sam Senior (`*.demo`) | No | Yes | Yes |
| Sasha Supervisor (`supervisor.demo`) | All attempts | Yes | Yes, and can reset the demo data |
| Alex Admin (`admin.demo`) | All attempts | Yes | Yes, and can reset the demo data |

## Architecture

FastAPI + SQLAlchemy + SQLite (PostgreSQL optional) on the server; React 18 + Vite + TypeScript on the screen. The server serves the built screens, so the demo is one process.

```
backend/app/
  api/         auth, chat (assistant), simulator (+ KC), platform (health, knowledge, audit, admin)
  services/
    kc/          the KC library: parse, validate, search
    simulator/   answer key loader, pure replay engine, scoring, sessions
    chat/        what the assistant may know for one turn, prompt and streaming
    knowledge/   KC ingest, search (SQLite FTS5 + optional meaning vectors)
    ai/          Gemini connection: key rotation, pacing, redaction, injection screening
    documents/   attachment reading: PDF, Word, text, OCR; malware scan
  models/      database tables       migrations/   Alembic
frontend/src/  pages (Simulator, Assistant, Knowledge Center, Audit), sim/ (EWL and Confluence screens)
```

Design decisions that matter:

- **The engine is pure and replay-based.** An attempt is a list of actions; the score and the screen state are rebuilt from that list, so results are reproducible and testable without a browser.
- **The answer key points at KC steps, never at its own copy of the text.** There is no second source to drift.
- **Only approved KCs are served to the assistant.** Placeholders and unapproved versions are not.
- **Untrusted text stays data.** Attachments and retrieved passages are wrapped and screened for instructions.

## Security and privacy

Synthetic data only; real documents are refused (attestation, sensitive-number screening). Local sign-in with scrypt-hashed passwords, lock-out, HttpOnly SameSite=Strict cookies and a CSRF header. Uploads are type-checked, scanned (Microsoft Defender when present) and pictures are re-encoded. The audit log is hash-chained and archived on reset. Raw AI output and usage logs are purged after 30 and 90 days.

## Tests

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Test
```

About 90 tests: the simulator (every scenario passes when played correctly, critical steps fail, penalties, no answer-key leak, role gating), the KC coverage rule, the assistant (named steps, follow-ups, "not covered", no placeholder answers, retrieval hit rate), sign-in, audit chain, migrations (including upgrading a database from the old SOP version), and the Gemini connection against a fake server.

## Limits

- One real KC (the demo). The client has 10+ per process; adding them is the work in "Adding or changing a KC".
- The EWL and Confluence screens are rebuilt from wireframes and flagged where a screen was assumed. They should be checked against the real screens when those arrive.
- Underwriting only. Claims are out of scope.
- Gemini output quality has not been evaluated; the offline path has.

## Files

| Path | Purpose |
|---|---|
| `knowledge_base/kc/` | The KC articles (the only knowledge) |
| `configuration/simulator/` | Answer keys, scenarios, scoring |
| `backend/`, `frontend/` | Server and screens |
| `scripts/check_gemini.py` | Tests the live Gemini connection with one small request |
| `scripts/download_models.py` | Downloads the optional search-by-meaning model |
| `start.ps1`, `run.bat`, `setup.bat`, `stop.*`, `open-app.ps1` | Windows helpers |
| `.env.example` | Settings (copy to `.env`) |
