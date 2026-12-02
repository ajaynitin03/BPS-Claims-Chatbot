"""Everything the assistant is allowed to know for one turn, gathered without spending an AI request.

Lookups are read-only and deterministic: the Knowledge Center (KC) steps the question is about, passages found by
search, and the person's own attachments. Each becomes a numbered source the reply can cite.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ChatAttachment, ChatMessage, Conversation
from app.services.ai import safety
from app.services.kc import library as kclib
from app.services.knowledge.retriever import FTSRetriever, section_text

_FOLLOW_UP = re.compile(r"(?i)^\s*(and|also|what about|how about|why|same|then)\b|\b(it|that|those|them)\b")


@dataclass
class Context:
    sources: list[dict] = field(default_factory=list)
    lookups: list[str] = field(default_factory=list)  # shown to the person: "Looked up …"
    images: list[ChatAttachment] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    def add(self, kind: str, title: str, section: str, text: str, **extra) -> None:  # noqa: ANN003
        self.sources.append({"n": len(self.sources) + 1, "kind": kind, "title": title, "section": section,
                             "text": text.strip(), **extra})


MAX_ATTACHMENTS = 4
ATTACHMENT_CHARS = 6000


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
    ctx.add("kc", f"{kc.kc_id} {kc.title}", f"Step {number}", f"Step {number}: {kclib.render_step(step)}{kclib.step_where(kc, step)}",
            kc_id=kc.kc_id, version=kc.version, step=number, link="/knowledge", instruction=kclib.render_step(step),
            places=[{"where": kclib.where(p), "callouts": p["callouts"]} for p in kclib.step_locations(kc, step)])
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
    have = {(s.get("kc_id"), s.get("step")) for s in ctx.sources if s.get("step")}
    for c in chunks:
        if c.chunk_id in seen:
            continue
        seen.add(c.chunk_id)
        step_no = re.match(r"Step (\d+)$", c.heading)
        if step_no and (c.doc_id, int(step_no.group(1))) in have:
            continue
        body = section_text(db, c)
        if used and used + len(body) > settings.retrieval_max_context_chars:
            break
        used += len(body)
        m = re.match(r"Step (\d+)$", c.heading)
        owner = kclib.get(c.doc_id) if m else None
        if owner is not None and _add_step(ctx, owner, int(m.group(1))):
            continue
        extra = {"step": int(m.group(1))} if m else {}
        ctx.add("kc", c.title, c.heading, body, kc_id=c.doc_id, version=c.version,
                link="/knowledge", **extra)


def _suggest(ctx: Context) -> list[str]:
    kinds = {s["kind"] for s in ctx.sources}
    if "kc" in kinds:
        return ["What is the next step?", "What if it does not match?", "Which system do I use for this?"]
    if "attachment" in kinds:
        return ["Summarise the attached file", "List anything missing or inconsistent in it"]
    return ["How do I process a VPP non automatic renewal?", "What do I do in step 14?"]


def build_context(db: Session, conversation: Conversation, history: list[ChatMessage],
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
        # a question an SME has said a step answers goes to that step first (see KC `asked_as`)
        asked = [(m, n) for m, n, _ in kclib.match_asked(text, set(served))[:2] if _add_step(ctx, m, n)]
        if asked:
            ctx.lookups.append(f"{asked[0][0].kc_id} step{'s' if len(asked) > 1 else ''} {', '.join(str(n) for _, n in asked)}")
        _add_knowledge_chunks(db, ctx, history, text, gate)
        if any(s["kind"] == "kc" for s in ctx.sources):
            ctx.lookups.append("the Knowledge Center articles")
    ctx.suggestions = _suggest(ctx)
    return ctx


def render_sources(sources: list[dict]) -> str:
    """The numbered block placed in the prompt. Everything in it is treated as data."""
    return "\n\n".join(safety.wrap_untrusted(str(s["n"]), f"{s['title']} | {s['section']}\n{s['text']}")
                       for s in sources)
