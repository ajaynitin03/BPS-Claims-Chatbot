# Underwriting Assistant: presentation guide

> Everything in the prototype is **synthetic demonstration data, not actual USSA policy or underwriting rules**. Say this first.

## 1. Say this in 30 seconds

"Our processing team checks 16 risk steps on each application. Most files finish early, so the later steps are unfamiliar, and the team has had no formal training. We built a prototype **Underwriting Assistant** that sits on their second screen. It walks them through any step, keeps their checklist so nothing is forgotten, shows what needs attention today, and sends risks to the underwriter. It runs on made-up data today. If you approve, the next step is to load our real steps and connect it to our systems."

## 2. The problem

| Today | Effect |
|---|---|
| The team has little or no training on the 16 steps | Doubts, guessing, waiting for someone to ask |
| Most files finish around steps 5 to 7 | When one goes to step 10 or 16, they have not done it before |
| Underwriting screen and knowledge are separate | Time spent searching |
| Steps can be forgotten | Rework, missed risks |

This is the problem as described by the team. It has not been measured: no figures for time lost or errors.

## 3. Who uses it

| Person | What they do |
|---|---|
| **Processing team** | Check the 16 steps, tick them off, ask questions, flag risks, hand over |
| **Underwriter** | Receives flagged risks and handovers, decides |
| **Senior underwriter / supervisor** | Decides referred files; gives the second approval on declines |

## 4. What we built, and why

### The assistant (the main product)

| Feature | Why it is there |
|---|---|
| Chat that answers in plain words, with numbered sources | Untrained people need simple answers they can check |
| Guide to all 16 steps, per product | So an unfamiliar step is not a blocker |
| 16-step checklist for any case number | Works beside their existing screen without connecting to it; shows what is left |
| Warning before handover if steps are unchecked | Stops forgotten steps |
| Flag a risk, send to underwriter | A clear, recorded handover instead of chat messages or memory |
| "What needs attention today?" | Tells each person where to start |
| Says when the guidance does not cover a question | Guessing is worse than asking a senior |
| File and picture attachments | Ask about a document directly |
| Saved chats | Come back to an earlier answer |

### The supporting workbench

| Screen | What it shows | Why |
|---|---|---|
| Overview | Counts of work and where files are held | A manager's view |
| Applications | All files; run the 16 checks automatically; what-if | Shows the same steps applied consistently |
| Documents | Upload, read scans, flag missing or mismatched items | Much checking is document checking |
| Review desk | Referrals, second approvals, evidence deadlines, items from the processing team | Nothing waits unseen |
| Claims | Missing paperwork and summaries | Shows the same idea can extend to claims |
| Knowledge | The guidance library and single questions | One place for approved text |
| Rules | The 16 steps and limits in readable form | The business can read what the system does |
| Audit log | Who did what, with tamper detection | Accountability |

## 5. The 16 steps (made up for the demonstration)

| # | Step | In plain words |
|---|---|---|
| 1 | Fast-track gate | Is the file clean and simple enough to finish now? |
| 2 | Completeness | Is anything blank? |
| 3 | Identity | Does the ID match the form? |
| 4 | Eligibility | Can this product be offered at all? |
| 5 | Territory | Is the location given and supported? |
| 6 | Exposure | Is the car, home or cover described properly? |
| 7 | Ownership | Do they own or rent what they want to insure? |
| 8 | Coverage | Do the cover choices fit together? |
| 9 | Prior insurance | Is previous insurance declared? |
| 10 | Loss history | Are past claims declared? (not for life) |
| 11 | Risk information | Are the risk questions answered? |
| 12 | Documents | Present, readable, in date, signed? |
| 13 | Duplicates | Is the same application already on file? |
| 14 | Contradictions | Do form and documents disagree? |
| 15 | Referral | Does someone with more authority need it? |
| 16 | Readiness | Summarise and hand over |

Products: auto, homeowners, renters, landlord, life.

## 6. How it works

```
Processing team asks a question
        |
        v
The app looks up the facts itself:
  their checklist, the step rules, the case, the guidance library, attached files
        |
        v
The AI (Google Gemini) writes a plain answer from those facts, with source numbers
        |
        v
If the AI is busy or unavailable: the app shows the looked-up facts directly
```

The 16 checks themselves are **fixed rules in files**, not AI. The same facts always give the same result.

## 7. Why we built it this way

| Choice | Reason |
|---|---|
| **Rules decide, AI explains, people approve** | A wrong AI sentence must never change an outcome |
| The AI answers from looked-up sources | Less chance of invented answers, and every answer can be checked |
| The checklist works for any case number | Useful before any integration exists |
| Steps and limits live in editable files | Real rules can replace made-up ones without rewriting the app |
| Two people for every decline or override | No single person, and never the system, declines |
| Made-up data only | The free AI service is not approved for real data |
| Free Gemini with pacing and a backup model | No cost for a demonstration; requests are spaced 4.5 seconds apart, up to 400 a day |
| Search by meaning runs on the laptop | Casual wording still finds the right guidance |

## 8. Safety

- Refuses to start if real data is switched on.
- Sign-in with roles; checks are enforced on the server.
- Refuses uploads and checklist notes that look like real ID or card numbers; masks such numbers and contact details in text before it goes to the AI.
- **Pictures attached in chat go to Google unmasked** (this can be switched off).
- Uploaded files are type-checked, and malware-scanned where Microsoft Defender is available. Instructions hidden inside documents are treated as ordinary text, not obeyed (a safeguard, not a guarantee).
- Tamper-evident audit log.

## 9. Under the hood (only if asked)

Web screens in React; server in Python (FastAPI); SQLite database (also tested on PostgreSQL); Gemini 3.5 Flash-Lite with 3.1 Flash-Lite as backup; runs on one Windows laptop.

## 10. Evidence it works

- 142 automated tests pass.
- A fresh installation from a copy of the project worked.
- All demonstrations passed in a browser.
- Questions an untrained team member would ask were tried against the real AI service.

This shows the software behaves as designed. It does **not** show that the answers or rules are right for real business, because both the rules and the test questions are made up.

## 11. Limits (say these before someone finds them)

- The 16 steps, the thresholds and the "how to do it" notes are invented.
- Not connected to any company system. The team ticks the steps themselves.
- The AI can be wrong. People must check the sources and ask a senior when unsure.
- Google's free service is sometimes busy.
- No company sign-on, no encryption of stored data, no security or privacy review.
- Not tested with many users, on Firefox or Safari, or on a second physical computer.

## 12. What we ask for

1. The real 16 steps, limits and referral rules, and a person who knows them to check the guidance.
2. Approval for an enterprise AI service (not the free one).
3. Access to the underwriting application's data, for example through an API.
4. Security, privacy and model-risk review.
5. A small pilot with a few team members, measuring time per case, files sent back for rework, and questions escalated.

## 13. Demonstration (about 8 minutes)

1. Sign in as **Priya Processor** → **Assistant**. Point at **Needs attention today** and ask it.
2. Start a checklist: `UW-48213`, auto. Tick steps 1 to 6.
3. Ask: *I am stuck on step 7. What do I check?* then *What if the names are different?*
4. Mark step 7 as a doubt. Flag step 8 as a risk, with a reason.
5. Ask: *What did I miss and what do I do next?*
6. **Send to underwriter**; show the warning; **Send anyway**.
7. Switch to **Uma Underwriter** → **Review desk** → **From the processing team**.
8. If time: open `APP-DEMO-01` and run the checks to show the fast track.

Longer script: [DEMO_GUIDE.md](DEMO_GUIDE.md).

## 14. Likely questions

| Question | Answer |
|---|---|
| Is this just a chatbot? | No. It also keeps checklists, warns about missed steps, shows today's priorities, passes risks to the underwriter and records everything. |
| Does the AI approve or decline? | No. It explains. Rules check; people decide. |
| What if the AI gives a wrong answer? | It can. It shows its sources, is told to say when it does not know, and cannot change any record. |
| Are these our real rules? | No, all made up. |
| Is it connected to our application? | Not yet. That is what we are asking approval to explore. |
| Where does the data go? | Records stay on this laptop. Question text and sources go to Google when the AI is used. Free-tier input may be used by Google, so only made-up data. |
| What would it cost? | The demonstration costs nothing. Real use needs enterprise AI, hosting, integration and reviews; none of that is estimated yet. |
| How was it built? | With an AI coding assistant, working to our requirements. The code needs a proper engineering and security review before any real use. |
| How long to go live? | Not estimated. It depends on approvals and on access to the real rules and systems. |

## 15. Before you walk in

- [ ] Close VS Code and spare tabs (the laptop is short of memory).
- [ ] Start the app: `powershell -ExecutionPolicy Bypass -File .\start.ps1`
- [ ] Want a clean demo? Sign in as **Sasha Supervisor** → **Reset demo data**. This also deletes saved chats and checklists.
- [ ] Choose **Colours: Professional** and press **Ctrl+F5**.
- [ ] Check internet, then ask one question to confirm the assistant shows **Gemini**.
- [ ] Rehearse section 13 once.
