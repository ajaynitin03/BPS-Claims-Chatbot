# KC Assistant

A chatbot for BPS employees who have a doubt while working. It answers **only** from Knowledge Center (KC) articles, and only about KC procedures, claims and quotes. There are no SOPs. It is a separate product from the training module, which lives on the `kc-academy` branch.

> **SYNTHETIC DEMONSTRATION DATA. NOT ACTUAL USSA POLICY OR UNDERWRITING RULES.**

## What an employee gets

* **Plain answers in the order they work.** "How do I open a member account?" returns the steps, written the way a colleague would explain them, with where to look (**EWL** on the left, **Confluence** on the right) instead of screen numbers nobody could know.
* **Only the KC.** If no approved article covers a question, it says so and points to the supervisor. It never guesses.
* **Only KC topics.** Procedures, claims and quotes. Anything else gets a short, polite refusal. Attempts to talk it out of its rules, or to inject instructions through a question or an attachment, are stopped before any model is called.
* **Layout that holds.** Long replies, tables, code and links wrap inside the chat card.
* **Step walker.** "I'm on a step" walks through an article with Back and Next and one-click questions about the current step.
* **Attachments.** Screenshots and documents can be added to a question. Personal data in text is redacted before it goes to a model. Pictures cannot be redacted, so they are sent as they are while the data is synthetic; set `CHAT_SEND_IMAGES=false` to send only the text read from them.

## Where the answers come from

One KC file (`knowledge_base/kc/*.kc.yaml`) feeds the answers, the Knowledge Center viewer and the retrieval index. Each step can carry the ways people actually ask about it (`asked_as`), and the retriever combines keyword, metadata and, when available, meaning search. Only articles with `status: approved` are served. A reply that names a KC step it was not shown is replaced by the KC text itself.

**Gemini is optional.** With a key in `.env` the reply is written by Gemini from the retrieved KC text. Without one, the app runs in offline mode and answers with the same KC text, structured. Both paths go through the same scope check and the same audit.

## Security and the audit log

Every question is written to a tamper-evident, hash-chained audit log: who asked, when, the outcome (answered, not covered, off topic, blocked) and the question text with personal data redacted, plus a hash of the original. Entries survive a chat being deleted. Supervisors see the questions the KCs could not answer on the **Questions** page, which shows which article to write or fix next. Passwords and sessions are hashed and HttpOnly, state changes need a custom header (CSRF guard), and uploads are scanned where Defender is available.

## Running it

See [SETUP.md](SETUP.md). On Windows: `setup.bat`, then `run.bat`, and `stop.bat` to stop.

## Adding or updating a KC

Knowledge Center page (supervisors): choose a `.kc.yaml` or `.md` file (a Word file becomes a Markdown draft), press Check, then Save. The previous version is kept under `data/kc_versions`, and the article page compares versions step by step.

## Tests

`backend`: `python -m pytest`. It includes a set of golden questions on the VPP renewal KC, scope and injection cases, retrieval, KC import and the platform rules. `frontend`: `npx tsc --noEmit` and `npm run build`.

## Known limits

* The KC articles are placeholders for the client's real ones. KC steps 11, 19 and 20 do not exist in the sample article.
* Answer quality with Gemini depends on the model and key, and could not be measured without one. The offline path is tested.
* Sign-in is a local demonstration. Real single sign-on and a production database are not built.
