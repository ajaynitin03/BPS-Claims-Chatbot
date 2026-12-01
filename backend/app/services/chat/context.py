"""Everything the assistant is allowed to know for one turn, gathered without spending an AI request.

Lookups are read-only and deterministic: named cases and claims, workspace lists, the knowledge base and the
person's own attachments. Each becomes a numbered source the reply can cite.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (Applicant, Application, ApprovalRequest, ChatAttachment, ChatMessage, Claim, Conversation,
                        EvidenceRequest, User, Worksheet)
from app.services.ai import safety
from app.services.ai.tasks import latest_run
from app.services.chat import steps, worksheets
from app.services.kc import library as kclib
from app.services.chat.attention import as_lines, attention
from app.services.claims.service import analyse
from app.services.documents.intake import effective_fields
from app.services.governance import CLOSED_STATUSES
from app.services.knowledge.retriever import FTSRetriever, section_text
from app.services.rules.engine import run_workflow
from app.services.rules.registry import Registry
from app.services.underwriting.service import current_facts, outstanding_items

MAX_CASES = 3
MAX_ATTACHMENTS = 4
ATTACHMENT_CHARS = 6000
LIST_ROWS = 15

# the middle part is a year (APP-2026-0007) or DEMO (APP-DEMO-03)
_APP_REF = re.compile(r"(?i)\bAPP[- ]?(\d{4}|DEMO)[- ]?(\d{1,4})\b")
_CLM_REF = re.compile(r"(?i)\bCLM[- ]?(\d{4}|DEMO)[- ]?(\d{1,4})\b")
_APP_SHORT = re.compile(r"(?i)\b(?:application|app|case)\s*(?:number|no\.?|#)?\s*(\d{1,4})\b(?![- ]\d)")
_CLM_SHORT = re.compile(r"(?i)\bclaim\s*(?:number|no\.?|#)?\s*(\d{1,4})\b(?![- ]\d)")
_REFERS_BACK = re.compile(
    r"(?i)\b(it|its|they|them|their|he|she|him|his|her)\b"
    r"|\b(this|that|the) (one|case|file|claim|application|applicant|claimant|customer)\b"
    r"|^\s*(and|also|why|what else|what('s| is| are)? (still )?(missing|outstanding)|which documents|"
    r"are there|summari[sz]e (it|this)?\s*$|draft (an|the|a short) (e-?mail|message|note))")
_FOLLOW_UP = re.compile(r"(?i)^\s*(and|also|what about|how about|why|same|then)\b|\b(it|that|those|them)\b")
_LIST = re.compile(r"(?i)\b(how many|list|show|which|what|any|count|number of|give me|all)\b")
_APPS = re.compile(r"(?i)\b(applications|apps|cases|files)\b")
_CLAIMS = re.compile(r"(?i)\bclaims\b")
_OVERVIEW = re.compile(r"(?i)\b(overview|dashboard|workload|queue|backlog|priorit\w+|needs? (my )?attention|overdue|"
                       r"due (today|soon|this week|in the next)|unfinished|pending approvals?|awaiting (a )?second|"
                       r"second approval|my day|to ?do today|where do i start|(sent|flagged) (to )?me)\b|"
                       r"\b(what|which|how many)\b.{0,60}\btoday\b")
_WANTS_REQUEST = re.compile(r"(?i)\b(request|ask (the applicant )?for|chase|send|draft|write)\b.{0,40}"
                            r"\b(info\w*|evidence|documents?|missing|outstanding|e-?mail)\b")

_APP_STATUS = [
    (r"second approval|pending approval", ["PENDING_SECOND_APPROVAL"]),
    (r"declin", ["HUMAN_DECLINE_REVIEW", "HUMAN_DECLINED_SIMULATED"]),
    (r"referr|human review|manual review", ["HUMAN_REVIEW"]),
    (r"evidence|information|waiting|awaiting|missing", ["AWAITING_EVIDENCE", "INFORMATION_REQUESTED"]),
    (r"fast.?track|passed", ["SIMULATED_FAST_TRACK_PASS"]),
    (r"\bready\b", ["READY_FOR_UNDERWRITER"]),
    (r"\bnew\b|not (yet )?(been )?evaluated", ["NEW"]),
    (r"\bapproved\b", ["HUMAN_APPROVED_SIMULATED"]),
]
_CLAIM_STATUS = [
    (r"await|missing|waiting|document|evidence", ["AWAITING_DOCUMENTS"]),
    (r"\bready\b", ["READY_FOR_ADJUSTER"]),
    (r"\bnew\b", ["NEW"]),
]
_PRODUCTS = {"auto": r"\b(auto|car|vehicle)\b", "homeowners": r"\bhome(owner)?s?\b", "renters": r"\brent(er|al)s?\b",
             "landlord": r"\blandlords?\b", "life": r"\blife (insurance|application|polic|case|file)"}


_ASKS_NEXT = re.compile(r"(?i)\b(next|forgot|forgotten|missed|left|remaining|pending steps|what now|where am i|stuck|"
                        r"what (do|should) i do|not (yet )?(done|checked|cleared))\b")
_STEP_FOLLOW_UP = re.compile(r"(?i)^\s*(and|what if|then|so|ok|okay)\b|\b(this|that) (step|check|one)\b|\b(it|there)\b")
_AFTER = re.compile(r"(?i)\b(after|beyond|past)\s+(step\s*)?\d|\bonwards?\b")
_STEP_PRODUCTS = {"auto": r"\b(auto|car|vehicle|motor)\b", "homeowners": r"\bhome ?(owner)?s?\b",
                  "renters": r"\brent(er|al)s?\b", "landlord": r"\blandlords?\b",
                  "life": r"\blife (insurance|application|polic|case|file|product)|\bfor (a )?life\b"}


@dataclass
class Context:
    sources: list[dict] = field(default_factory=list)
    lookups: list[str] = field(default_factory=list)  # shown to the person: "Looked up …"
    images: list[ChatAttachment] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    action: dict | None = None

    def add(self, kind: str, title: str, section: str, text: str, **extra) -> None:  # noqa: ANN003
        self.sources.append({"n": len(self.sources) + 1, "kind": kind, "title": title, "section": section,
                             "text": text.strip(), **extra})


def _words(value: str) -> str:
    return value.replace("_", " ").lower()


def _plain(item: str) -> str:
    """`document: lease_agreement` becomes `document: lease agreement`."""
    return re.sub(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b", lambda m: m.group(0).replace("_", " "), item)


def _list(items: list[str]) -> str:
    return "; ".join(_plain(x) for x in items) or "none"


def _fields(value) -> str:  # noqa: ANN001
    if isinstance(value, dict):
        return ", ".join(f"{_words(str(k))}: {_fields(v)}" for k, v in value.items() if v not in (None, "", [], {}))
    if isinstance(value, list):
        return "; ".join(_fields(v) for v in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value) if value is not None else "not given"


# ---- which cases is this about? ----------------------------------------------------------------------

def find_refs(db: Session, text: str) -> list[str]:
    """Application and claim numbers named in the text, including applicant names and "claim 4"."""
    refs: list[str] = []
    for prefix, pattern in (("APP", _APP_REF), ("CLM", _CLM_REF)):
        refs += [f"{prefix}-DEMO-{int(n):02d}" if y.upper() == "DEMO" else f"{prefix}-{y}-{int(n):04d}"
                 for y, n in pattern.findall(text)]
    for pattern, column in ((_APP_SHORT, Application.application_number), (_CLM_SHORT, Claim.claim_number)):
        for n in pattern.findall(text):
            hit = db.scalar(select(column).where(column.like(f"%-{int(n):04d}")).order_by(column.desc()))
            if hit:
                refs.append(hit)
    lowered = f" {re.sub(r'[^a-z0-9]+', ' ', text.lower())} "
    for person in db.scalars(select(Applicant)):
        if f" {person.full_name.lower()} " in lowered:
            refs += [a.application_number for a in person.applications]
    for claim in db.scalars(select(Claim)):
        if f" {claim.claimant_name.lower()} " in lowered and claim.claim_number not in refs and "claim" in lowered:
            refs.append(claim.claim_number)
    return list(dict.fromkeys(refs))[:MAX_CASES]


def _refs_for_turn(db: Session, conversation: Conversation, history: list[ChatMessage], text: str,
                   has_files: bool) -> list[str]:
    """Cases named in the message; otherwise the case already being discussed, if the message points back to it."""
    refs = find_refs(db, text)
    if refs:
        return refs
    if has_files or not _REFERS_BACK.search(text) or _APPS.search(text) or _CLAIMS.search(text):
        return [conversation.case_ref] if conversation.case_ref and not history else []
    for message in reversed(history):
        previous = list(dict.fromkeys(s["case_ref"] for s in message.sources if s.get("case_ref")))
        if previous:
            return previous[:MAX_CASES]
    return [conversation.case_ref] if conversation.case_ref else []


# ---- case and claim records --------------------------------------------------------------------------

def _add_application(db: Session, ctx: Context, registry: Registry, app: Application, wants_request: bool) -> None:
    number, d = app.application_number, current_facts(db, app, registry)["derived"]
    title = f"Application {number}"
    extra = {"case_ref": number, "link": f"/applications/{number}"}
    ctx.add("case", title, "Overview", "\n".join([
        f"Applicant: {app.applicant.full_name}", f"Product: {app.product_line}", f"Status: {_words(app.status)}",
        f"Priority: {app.priority}", f"Received: {app.received_at.date().isoformat()}",
        f"Coverage requested: {_fields(app.data.get('coverage'))}",
        f"Exposure: {_fields(app.data.get('exposure'))}"]), **extra)
    ctx.add("case", title, "Missing evidence and issues", "\n".join([
        f"Missing fields: {_list(d['missing_required_fields'])}",
        f"Missing documents: {_list(d['missing_documents'])}",
        f"Illegible documents: {_list(d['illegible_documents'])}",
        f"Expired documents: {_list(d['expired_documents'])}",
        f"Unsigned documents: {_list(d['unsigned_documents'])}",
        f"Contradictions and mismatches: {_list(d['contradictions'] + d['identity_mismatches'] + d['ownership_mismatches'])}",
        f"Duplicates: {_list(d['all_duplicates'])}",
        f"Referral triggers: {_list(d['referral_triggers'])}",
        f"Eligibility and coverage issues: {_list(d['eligibility_violations'] + d['coverage_violations'])}"]), **extra)
    run = latest_run(db, app.id)
    if run:
        lines = [f"Result of the last check: {_words(run.final_status)}"]
        lines += [f"Check {e.sequence} ({e.scenario_name}): {_words(e.outcome)} - {e.reason}"
                  for e in run.executions if e.outcome in ("FAIL", "REFER", "PENDING_EVIDENCE", "ERROR")]
        lines.append(f"Checks passed: {sum(e.outcome == 'PASS' for e in run.executions)} of {len(run.executions)}")
        ctx.add("case", title, "Underwriting checks", "\n".join(lines), **extra)
    else:
        preview = run_workflow(registry.workflow, current_facts(db, app, registry), app.product_line)
        lines = [f"Preview only, the checks have not been run and saved. Expected result: {_words(preview.final_status)}"]
        lines += [f"Check {e.sequence} ({e.scenario_name}): {_words(e.outcome)} - {e.reason}" for e in preview.executions
                  if e.outcome in ("FAIL", "REFER", "PENDING_EVIDENCE", "ERROR")]
        ctx.add("case", title, "Underwriting checks", "\n".join(lines), **extra)
    documents = []
    for doc in sorted(app.documents, key=lambda x: x.id):
        fields, _ = effective_fields(doc)
        pairs = ", ".join(f"{_words(k)}: {v}" for k, v in list(fields.items())[:8])
        documents.append(f"{_words(doc.doc_type)} ({doc.filename}): {pairs or 'no fields read'}")
    ctx.add("case", title, "Documents on file", "\n".join(documents) or "No documents on file.", **extra)
    ctx.lookups.append(title)
    items = outstanding_items(d)
    if wants_request and items and ctx.action is None and app.status not in CLOSED_STATUSES | {"PENDING_SECOND_APPROVAL"}:
        ctx.action = {"type": "request_evidence", "application_number": number,
                      "applicant": app.applicant.full_name, "items": [_plain(i) for i in items][:20]}


def _add_claim(db: Session, ctx: Context, registry: Registry, claim: Claim) -> None:
    a = analyse(db, claim, registry)
    number, title = claim.claim_number, f"Claim {claim.claim_number}"
    extra = {"case_ref": number, "link": f"/claims/{number}"}
    ctx.add("case", title, "Claim record", "\n".join(
        [f"Claim type: {a['claim_type_name']}", f"Claimant: {claim.claimant_name}", f"Status: {_words(claim.status)}",
         f"Loss date: {claim.loss_date}", f"Policy: {claim.policy_number}"]
        + [f"{_words(k)}: {_fields(v)}" for k, v in claim.data.items()]), **extra)
    ctx.add("case", title, "Missing documents and checks", "\n".join([
        f"Missing documents: {_list(a['missing_documents'])}", f"Missing fields: {_list(a['missing_fields'])}",
        f"Inconsistencies: {_list(a['inconsistencies'])}"]), **extra)
    if a["extracted"]:
        ctx.add("case", title, "Documents on file", "\n".join(
            f"{_words(d['doc_type'])}: " + ", ".join(f"{_words(k)}: {v}" for k, v in list(d["fields"].items())[:8])
            for d in a["extracted"]), **extra)
    ctx.lookups.append(title)


# ---- workspace lists ---------------------------------------------------------------------------------

def _filters(text: str, table: list) -> list[str]:
    for pattern, statuses in table:
        if re.search(pattern, text, re.I):
            return statuses
    return []


def _counts(statuses: list[str]) -> str:
    return ", ".join(f"{_words(s)} {n}" for s, n in sorted(Counter(statuses).items(), key=lambda x: -x[1])) or "none"


def _add_list(db: Session, ctx: Context, text: str, model, number_column, noun: str, table: list) -> None:  # noqa: ANN001
    statuses = _filters(text, table)
    product = next((p for p, rx in _PRODUCTS.items() if re.search(rx, text, re.I)), None)
    query = select(model).order_by(number_column)
    if product:
        query = query.where(model.product_line == product)
    rows = db.scalars(query).all()
    matching = [r for r in rows if not statuses or r.status in statuses]
    lines = [f"All {product or ''} {noun} by status: {_counts([r.status for r in rows])}".replace("  ", " "),
             f"Matching this question: {len(matching)}"
             + (f" ({', '.join(_words(s) for s in statuses)})" if statuses else "")]
    for row in matching[:LIST_ROWS]:
        who = row.applicant.full_name if model is Application else row.claimant_name
        lines.append(f"{getattr(row, number_column.key)} | {who} | {row.product_line} | {_words(row.status)}")
    if len(matching) > LIST_ROWS:
        lines.append(f"... and {len(matching) - LIST_ROWS} more.")
    ctx.add("lookup", f"{noun.capitalize()} list", product or "all products", "\n".join(lines),
            link=f"/{noun}")
    ctx.lookups.append(f"{noun.capitalize()} list")


def _add_overview(db: Session, ctx: Context, registry: Registry, owner: str) -> None:
    today = date.today()
    approvals = db.scalars(select(ApprovalRequest).where(ApprovalRequest.status == "pending")).all()
    evidence = db.scalars(select(EvidenceRequest).where(EvidenceRequest.status == "open")
                          .order_by(EvidenceRequest.due_date)).all()
    overdue = [e for e in evidence if e.due_date < today]
    user = db.scalar(select(User).where(User.username == owner))
    lines = [f"Today: {today.isoformat()}", "Needs attention today:", *as_lines(attention(db, registry, user, today)),
             f"Applications by status: {_counts(list(db.scalars(select(Application.status))))}",
             f"Claims by status: {_counts(list(db.scalars(select(Claim.status))))}",
             f"Decisions waiting for a second approval: {len(approvals)}"]
    lines += [f"  {r.application.application_number}: {_words(r.action)}, proposed by {r.proposed_by}"
              for r in approvals[:8]]
    lines.append(f"Open evidence requests: {len(evidence)}, of which overdue: {len(overdue)}")
    lines += [f"  {e.application.application_number}: due {e.due_date.isoformat()}"
              + (" (overdue)" if e.due_date < today else "") for e in evidence[:8]]
    high = db.scalars(select(Application.application_number).where(
        Application.priority == "high", Application.status.not_in(CLOSED_STATUSES)).limit(10)).all()
    lines.append(f"High priority open applications: {', '.join(high) or 'none'}")
    ctx.add("lookup", "Needs attention today", "for you", "\n".join(lines), link="/")
    ctx.lookups.append("what needs attention today")


# ---- attachments and knowledge -----------------------------------------------------------------------

def _add_attachments(db: Session, ctx: Context, conversation: Conversation, history: list[ChatMessage],
                     message: ChatMessage) -> None:
    """Files from this message, then earlier ones in the same chat, newest first."""
    ids: list[int] = []
    for m in [message, *reversed(history)]:
        ids += [a["id"] for a in m.attachments if a["id"] not in ids]
    rows = {a.id: a for a in db.scalars(select(ChatAttachment).where(
        ChatAttachment.conversation_id == conversation.id, ChatAttachment.id.in_(ids)))}
    current = {a["id"] for a in message.attachments}
    talks_about_image = re.search(r"(?i)\b(image|photo|picture|screenshot|scan)\b", message.content)
    for attachment_id in ids[:MAX_ATTACHMENTS]:
        a = rows.get(attachment_id)
        if a is None:
            continue
        if a.kind == "image" and (a.id in current or talks_about_image):
            ctx.images.append(a)
        text = a.text_content[:ATTACHMENT_CHARS] or ("(a picture with no readable text)" if a.kind == "image"
                                                     else "(no text could be read)")
        ctx.add("attachment", a.filename, "text read from the image" if a.kind == "image" else "attached file", text)


def _add_knowledge(db: Session, ctx: Context, history: list[ChatMessage], text: str, product: str | None,
                   gate: str) -> None:
    query = text
    previous = next((m.content for m in reversed(history) if m.role == "user"), "")
    if previous and len(text.split()) <= 9 and _FOLLOW_UP.search(text):
        query = f"{previous} {text}"  # "and for renters?" needs the earlier question to mean anything
    settings = get_settings()
    chunks = FTSRetriever(settings.index_path).search(db, query[:500], product_line=product,
                                                      top_k=settings.retrieval_top_k, gate=gate)
    used, sections = 0, set()
    for c in chunks:
        if (c.doc_id, c.heading) in sections:
            continue  # the whole section is already included
        sections.add((c.doc_id, c.heading))
        text = section_text(db, c)
        if used and used + len(text) > settings.retrieval_max_context_chars:
            break
        used += len(text)
        ctx.add("knowledge", c.title, c.heading, text, doc_id=c.doc_id, version=c.version, link="/knowledge")


def _step_numbers(text: str, history: list[ChatMessage], sheet_next: int | None) -> list[int]:
    """Which steps this message is about: named, hinted at, carried on from the last answer, or simply next."""
    named = steps.numbered_steps(text)
    previous = next((list(dict.fromkeys(s["step"] for s in m.sources if s.get("step")))
                     for m in reversed(history) if m.role == "assistant" and any(s.get("step") for s in m.sources)), [])
    asks_next = bool(_ASKS_NEXT.search(text))
    if named:
        if _AFTER.search(text):
            named += [n for n in range(max(named) + 1, max(named) + 4) if n <= 16]
        return list(dict.fromkeys(named))
    if asks_next and sheet_next:
        return [sheet_next]
    topics = steps.topic_steps(text)
    if topics:
        return topics
    if previous and re.search(r"(?i)\bnext\b", text):
        return [min(16, max(previous) + 1)]
    if previous and (asks_next or _STEP_FOLLOW_UP.search(text)):
        return previous[:2]
    return []


def _add_steps(ctx: Context, registry: Registry, numbers: list[int], product: str | None) -> None:
    for number in numbers[:8]:
        title, body = steps.step_text(registry, number, product)
        ctx.add("step", title, f"how to do it, {product}" if product else "how to do it",
                body if len(numbers) <= 3 else body[:900], step=number)
        ctx.lookups.append(title)


def _suggest(ctx: Context, refs: list[str]) -> list[str]:
    if any(s["kind"] in ("step", "checklist") for s in ctx.sources):
        return ["What if it does not pass?", "What is the next step?", "Which documents do I need?"]
    if any(r.startswith("APP") for r in refs):
        return ["Why is it in this status?", "What is still missing?",
                "Draft an email requesting the missing documents"]
    if refs:
        return ["Which documents are still missing?", "Summarise this claim", "Are there any inconsistencies?"]
    kinds = {s["kind"] for s in ctx.sources}
    if "attachment" in kinds:
        return ["Summarise the attached file", "List anything missing or inconsistent in it"]
    if "lookup" in kinds:
        return ["Which of these should I do first?", "Which information requests are overdue today?",
                "Show applications awaiting evidence"]
    if "kc" in kinds:
        return ["What is the next step?", "What if it does not match?", "Which system do I use for this?"]
    if "knowledge" in kinds:
        return ["Explain that in plain language", "What documents would be needed?"]
    return ["Give me an example", "Make it shorter"]


_KC_ID = re.compile(r"(?i)\bKC-[A-Z]+-[A-Z]+-\d{3}\b")
_STEP_REF = re.compile(r"(?i)\bsteps?\s*(?:no\.?|number|#)?\s*(\d{1,2})((?:\s*(?:,|and|to|-|–|&)\s*\d{1,2})*)")
_NEXT = re.compile(r"(?i)\b(next|after (that|this)|then what|what now|what do i do now|following step)\b")
_BEFORE = re.compile(r"(?i)\b(previous|before (that|this)|last step)\b")
_SAME_STEP = re.compile(r"(?i)\b(what if|why|how|where|which)\b.{0,40}\b(this|that|it)\b|^\s*(and|so|ok|okay)\b")


def _named_steps(text: str) -> list[int]:
    out: list[int] = []
    for first, rest in _STEP_REF.findall(text):
        numbers = [int(first), *[int(n) for n in re.findall(r"\d{1,2}", rest)]]
        if re.search(r"(?i)\bto\b|-|–", rest) and len(numbers) == 2 and numbers[0] < numbers[1] <= numbers[0] + 6:
            numbers = list(range(numbers[0], numbers[1] + 1))
        out += numbers
    return list(dict.fromkeys(out))


def _previous_kc(history: list[ChatMessage]) -> tuple[str | None, list[int]]:
    """The article and steps the last answer was about, so "what is next?" means something."""
    for m in reversed(history):
        if m.role == "assistant" and any(s.get("kc_id") for s in m.sources):
            kc_id = next(s["kc_id"] for s in m.sources if s.get("kc_id"))
            return kc_id, list(dict.fromkeys(s["step"] for s in m.sources if s.get("kc_id") == kc_id and s.get("step")))
    return None, []


def _add_step(ctx: Context, kc: kclib.KC, number: int) -> bool:
    step = kc.step(number)
    if step is None:
        return False
    ctx.add("kc", f"{kc.kc_id} {kc.title}", f"Step {number}", f"Step {number}: {kclib.render_step(step)}",
            kc_id=kc.kc_id, version=kc.version, step=number, link="/knowledge")
    return True


def _add_knowledge_chunks(db: Session, ctx: Context, history: list[ChatMessage], text: str, gate: str) -> None:
    query = text
    previous = next((m.content for m in reversed(history) if m.role == "user"), "")
    if previous and len(text.split()) <= 9 and _FOLLOW_UP.search(text):
        query = f"{previous} {text}"
    settings = get_settings()
    chunks = FTSRetriever(settings.index_path).search(db, query[:500], doc_types=["kc"],
                                                      top_k=settings.retrieval_top_k, gate=gate)
    used, seen = 0, set()
    for c in chunks:
        if c.chunk_id in seen:
            continue
        seen.add(c.chunk_id)
        body = section_text(db, c)
        if used and used + len(body) > settings.retrieval_max_context_chars:
            break
        used += len(body)
        m = re.match(r"Step (\d+)$", c.heading)
        extra = {"step": int(m.group(1))} if m else {}
        ctx.add("kc", c.title, c.heading, body, kc_id=c.doc_id, version=c.version,
                link="/knowledge", **extra)


def build_context(db: Session, registry: Registry, conversation: Conversation, history: list[ChatMessage],
                  message: ChatMessage, gate: str = "strict") -> Context:
    """Sources for one turn: the named Knowledge Center steps, else what the KCs say about the question.

    Only approved KCs are ever served. When nothing matches, no source is added, and the reply says the KCs do not
    cover it rather than guessing.
    """
    ctx = Context()
    text = message.content or ""
    served = {k.kc_id: k for k in kclib.library().values() if not k.placeholder and k.status == "approved"}
    named = _KC_ID.search(text)
    previous_id, previous_steps = _previous_kc(history)
    kc = served.get(named.group(0).upper()) if named else None
    kc = kc or served.get(previous_id or "")
    if kc is None and len(served) == 1:
        kc = next(iter(served.values()))
    numbers = _named_steps(text)
    if not numbers and kc and previous_steps:
        if _NEXT.search(text):
            numbers = [previous_steps[-1] + 1]
        elif _BEFORE.search(text):
            numbers = [previous_steps[0] - 1]
        elif _SAME_STEP.search(text) and len(text.split()) <= 14:
            numbers = previous_steps[:2]
    if kc and numbers:
        shown = [n for n in numbers[:6] if _add_step(ctx, kc, n)]
        if shown:
            ctx.lookups.append(f"{kc.kc_id} step{'s' if len(shown) > 1 else ''} {', '.join(map(str, shown))}")
    _add_attachments(db, ctx, conversation, history, message)
    if text and not any(s["kind"] == "kc" for s in ctx.sources):
        _add_knowledge_chunks(db, ctx, history, text, gate)
        if any(s["kind"] == "kc" for s in ctx.sources):
            ctx.lookups.append("the Knowledge Center articles")
    ctx.suggestions = _suggest(ctx, [])
    return ctx


def render_sources(sources: list[dict]) -> str:
    """The numbered block placed in the prompt. Everything in it is treated as data."""
    return "\n\n".join(safety.wrap_untrusted(str(s["n"]), f"{s['title']} | {s['section']}\n{s['text']}")
                       for s in sources)
