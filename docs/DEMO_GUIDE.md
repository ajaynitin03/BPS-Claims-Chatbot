# Stakeholder demonstration guide

About 20 minutes. Everything shown is **synthetic demonstration data, not actual USSA policy or underwriting rules**. Say so at the start.

## Before the meeting
1. Close heavy applications, then run `powershell -ExecutionPolicy Bypass -File .\start.ps1`.
2. Sign in as **Sasha Supervisor**, click **Reset demo data**, then **Switch person** to **Priya Processor**.
3. Check the **AI service** card. Rehearse in the mode you will present in. Local mode is the safe choice for sections 1–6; with Gemini, free-tier quota can run out mid-demo (answers then fall back, with a notice).
4. Have the folder `synthetic_data\documents` open for uploads.

The in-app **Demo guide** button (left rail) jumps to each case. **Ctrl+K** jumps anywhere.

## Opening (2 min): the sign-in screen and Overview
Show that each person has a role and an authority level. On Overview, point out the six headline figures, where files end up, and which checks hold them. All figures come from the database.
Message: *rules decide, AI explains, people approve.*

## 1 — Fast-track pass (2 min)
**Do:** Applications → `APP-DEMO-01` → **Run underwriting checks** (or **Run the checks again**), then **Verify reproducibility**.
**Observe:** the first check passes; checks 2–16 are hatched as skipped; the result appears beside the name; a band names the rule that stopped the run.
**Say:** the stop condition is configuration. Duplicate and contradiction checks are still applied before the shortcut can pass.

## 2 — All sixteen checks and what-if (4 min)
**Do:** `APP-DEMO-02` → run → choose a check for rule, inputs and evidence. Then **What-if** → change dwelling coverage to `1500000`.
**Observe:** all 16 execute. The simulation reroutes to human review as you type.
**Say:** the simulator runs the real engine on a copy. Nothing is saved.

## 3 — Missing evidence, read from a scan (3 min)
**Do:** `APP-DEMO-03` → run. **Documents** → upload `demo03_missing_evidence\lease_agreement_scan.png` → tick the confirmation → Upload → **View** → **Run the checks again**.
**Observe:** first *Awaiting evidence* with the lease named and nothing adverse. The scan is read on this computer and marked *Read by OCR · verify*. The re-run reaches a fast-track pass and both runs stay in history.

## 4 — Contradiction, authority and two people (5 min)
**Do:** `APP-DEMO-04` → run. Open **Ask** → *Explain scenario 14*. Under **Review & history** try **Approve (simulated)** as the processor (refused). Switch to **Uma Underwriter** (refused: level 1). Switch to **Sam Senior Underwriter** and record it.
**Observe:** VIN and model year disagree. Only sufficient authority can decide; scenario results are unchanged.
**Do:** switch to **Sasha Supervisor** → **Review desk** → **Second approvals** → approve the waiting decline.
**Observe:** a decline needs two different people. Show **Evidence follow-up** with on-track, reminder-due and overdue requests.

## 5 — Claims intelligence (3 min)
**Do:** Claims → `CLM-DEMO-05` → upload `demo05_claim\contractor_estimate.txt` and `demo05_claim\photos_description.txt` → **Generate summary** → *Summarise the submitted claim documents* under **Ask the guidance**.
**Observe:** missing items clear; the estimate appears in the summary with citations; there is no approve or pay button.
**Security moment (optional):** upload `security_test\prompt_injection_note.txt`. It is flagged, moves the claim to *Needs review*, and changes nothing else.

## 6 — Knowledge answers and the controls behind them (3 min)
**Do:** Knowledge → ask about renters personal property limits → open a source → ask *What is the weather in Paris?*
**Observe:** the current version (up to $75,000) is used, not the superseded $50,000 one; the off-topic question is refused.
**Do:** **Rules** → choose a check. **Audit log** → **Verify chain**.
**Observe:** the live rules, readable by a business user; the audit trail confirms it has not been altered.

## 7 — The assistant on the second screen (8 min; show this first if time is short)
**Set the scene:** the processing team works in their underwriting system and keeps the assistant open beside it. Most files finish early, so later steps are unfamiliar.

**Do:** sign in as **Priya Processor** → **Assistant**. Point at **Needs attention today**, then click **What needs attention today?** Open a new chat and start a checklist with a made-up number such as `UW-48213`, product *auto*. Tick steps 1 to 6.
**Ask:** *I am stuck on step 7. What do I check?* then *What if the names are different?*
**Do:** mark step 7 **?** with a note; flag step 8 as a **risk** with a reason.
**Ask:** *What did I miss and what do I do next?*
**Do:** **Send to underwriter** and show the warning about unchecked steps, then **Send anyway**.
**Do:** switch to **Uma Underwriter** → **Review desk** → **From the processing team**.
**Observe:** the answers cite the playbook; the risk, the doubt and the unchecked steps reach the underwriter; nothing is approved or declined by the team or the AI.

Needs the Gemini key for conversational answers. Offline it still shows the step guidance itself. Free Gemini can be busy: rehearse.

## Likely questions
| Question | Honest answer |
|---|---|
| Are these our rules? | No. All sixteen are invented. Replacing them means editing validated YAML. |
| Does the AI decide? | No. Rules produce outcomes; people record decisions. |
| How accurate is it? | It matches its own synthetic data. That says nothing about real files. See `docs\EVALUATION_REPORT.md`. |
| Can it read scans? | Printed text, yes, with a human check. Not handwriting or authenticity. |
| Is it connected to our systems? | No. Integrations are mock interfaces. |
| Can we use real data now? | No. That needs security, privacy and model-governance approval, single sign-on and an enterprise AI tenancy. |
| Will it answer any insurance question? | No. It can miss or return passages that do not answer; read the citations. |

## What to ask the business for next
The real scenario definitions and decision tables, referral authority levels, a few anonymised file layouts (after approval), and current volumes and pain points.
