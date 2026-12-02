# KC Academy and Simulator

Training for BPS claims staff, built only on Knowledge Center (KC) articles. There are no SOPs. Everything a trainee is taught, practises or is tested on comes from the KC, and the product shows the same two screens they use at work: EWL on the left, Confluence on the right.

> **SYNTHETIC DEMONSTRATION DATA. NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

This is the **training product**. The employee question-and-answer assistant is a separate product on the `kc-chatbot` branch.

## The learner's journey

1. **Watch the video** (VPP Non-Automatic Renewal, 11:32, 19 chapters, transcript, "in the KC" panel). The server counts real watching from the player's heartbeats; skipping ahead earns nothing. 90% is required.
2. **Knowledge check**: 8 questions drawn from the KC, shuffled each time, pass mark 80%.
3. **Practise in the simulator**: three required cases must be passed in Test mode before the final opens. This replaces the old "live playground".
4. **Final assessment**: 20 questions across every stage, 30 minutes, 3 attempts a day, pass mark 80%.
5. **Certificate** with a verifiable code.

An optional 84-second film, *Why this work matters: Eleanor*, explains the human side before the steps.

## The simulator

Guided, Practice and Test modes. Every attempt draws a new member, address and case number, so nothing can be memorised. Scoring is checked step by step against the KC: critical steps must be right to pass, and a slip inside an otherwise correct critical step costs points without failing the run. Seven plain cases plus three cases with a person behind them:

* **Eleanor's ring**: a widow staying with her daughter after a house fire (address mismatch).
* **Priya's first policy**: an anxious first-time policyholder and a misread Member Number.
* **Walter's workshop**: a widower doing the paperwork his wife always did, and a system error.

In these, a short briefing introduces the person, and at set points you choose what to say or do. That is scored separately as **care** and never changes pass or fail. The wording of those moments is written by the product team, not taken from the KC, and should be reviewed by the client's training and quality team.

## Supervisors

Team view: progress, weak KC steps, assignments with due dates, CSV export, replay of any attempt. Academy view: funnel from video to certificate, who is stuck where, per-learner detail, which questions are missed most.

## Tamper-evident audit log

Every start, finish, assignment and import is written to a hash-chained audit log. Verify it from the Audit page.

## Running it

See [SETUP.md](SETUP.md). On Windows: `setup.bat`, then `run.bat`, and `stop.bat` to stop.

## Tests

`backend`: `python -m pytest` (simulator, scoring, stories, Academy rules, KC import, platform). `frontend`: `npx tsc --noEmit` and `npm run build`.

## Story films

`scripts/films/` builds the films: one timed page (`film.html`), one spec per film (`specs/*.json`, the captions and when each appears), and a generated music pad. To change a film, edit its spec and run `python scripts/films/build_film.py scripts/films/specs/<name>.json knowledge_base/academy/media` (needs Playwright's Chromium, ffmpeg and numpy; a film takes about as long to build as it runs). To add a voice later, replace the audio track of the `.mp4` and keep the file name.

## Known limits

* The KC articles are placeholders for the client's real ones. KC steps 11, 19 and 20 do not exist in the sample article, and the video skips them too.
* The video's transcript was derived from its on-screen captions, not from audio.
* The three story films (Eleanor, Priya, Walter) are captioned motion pieces with a generated music bed and no voice. The people and wording are written by the product team, not taken from a KC, so the client's training team should review them before use.
* Sign-in is a local demonstration. Real single sign-on and a production database are not built.
