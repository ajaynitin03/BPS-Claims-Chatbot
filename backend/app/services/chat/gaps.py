"""Two safeguards around the assistant's answers.

1. Gaps: when nobody can answer a question from the KCs, the question is kept so a supervisor can see which KC is
   missing. Questions that are asked again are counted, not listed twice.
2. Answer check: a reply that names a KC step the assistant was never shown is replaced by the KC text itself.
"""
from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import KCGap

NOT_COVERED = re.compile(r"(?i)isn['’]t covered in the KCs")
_GREETING = re.compile(r"(?i)^\s*(hi|hello|hey|good (morning|afternoon|evening)|thanks|thank you|ok|okay)\b")
_STEP_WORD = re.compile(r"(?i)\bsteps?\s*(?:no\.?|number|#)?\s*(\d{1,2})((?:\s*(?:,|and|to|-|–|&)\s*\d{1,2})*)")
_FILLER = re.compile(r"(?i)\b(the|a|an|is|are|do|does|did|i|we|you|to|of|for|in|on|what|how|can|please)\b")


def normalize(question: str) -> str:
    text = re.sub(r"[^a-z0-9 ]+", " ", question.casefold())
    return re.sub(r"\s+", " ", _FILLER.sub(" ", text)).strip()[:200]


def is_gap(question: str, kc_sources: list[dict], has_attachment: bool, reply_text: str) -> bool:
    if has_attachment or _GREETING.match(question) or len(question.strip()) < 6:
        return False
    return not kc_sources or bool(NOT_COVERED.search(reply_text or ""))


def log_gap(db: Session, question: str, username: str, conversation_id: int | None) -> None:
    key = normalize(question)
    if not key:
        return
    db.add(KCGap(question=question.strip()[:600], normalized=key, username=username, conversation_id=conversation_id))


def summarize(db: Session, include_handled: bool = False) -> list[dict]:
    """One row per distinct question: how often it was asked, by how many people, and when last."""
    q = (select(KCGap.normalized, func.count(KCGap.id), func.count(func.distinct(KCGap.username)),
                func.max(KCGap.created_at), func.min(KCGap.id), func.max(KCGap.handled))
         .group_by(KCGap.normalized).order_by(func.count(KCGap.id).desc(), func.max(KCGap.created_at).desc()).limit(200))
    if not include_handled:
        q = q.where(KCGap.handled.is_(False))
    rows = []
    for key, asked, people, last, first_id, handled in db.execute(q):
        sample = db.get(KCGap, first_id)
        rows.append({"key": key, "question": sample.question if sample else key, "asked": asked, "people": people,
                     "last_asked": last.isoformat() if last else None, "handled": bool(handled)})
    return rows


def set_handled(db: Session, key: str, handled: bool) -> int:
    rows = list(db.scalars(select(KCGap).where(KCGap.normalized == key)))
    for r in rows:
        r.handled = handled
    return len(rows)


# ---- answer check -------------------------------------------------------------------------------------

def _numbers(text: str) -> set[int]:
    out: set[int] = set()
    for m in _STEP_WORD.finditer(text or ""):
        out.add(int(m.group(1)))
        out.update(int(n) for n in re.findall(r"\d{1,2}", m.group(2)))
    return out


def unsupported_steps(reply: str, sources: list[dict], question: str, history_text: str = "") -> list[int]:
    """KC step numbers the reply names that no source, the question or the earlier chat contains."""
    seen: set[int] = set()
    for s in sources:
        if s.get("step"):
            seen.add(int(s["step"]))
        seen |= _numbers(s.get("text", ""))
    seen |= _numbers(question) | _numbers(history_text)
    code_free = re.sub(r"```.*?```|`[^`\n]*`", "", reply or "", flags=re.S)
    return sorted(_numbers(code_free) - seen)
