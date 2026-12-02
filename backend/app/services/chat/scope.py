"""What the assistant is for: the Knowledge Center, claims and quotes. Everything else gets a short, polite refusal.

Decided before any AI request is made, so an off-topic or hostile message costs no quota and cannot steer the model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.ai import safety

_GREETING = re.compile(r"(?i)^\s*(hi|hello|hey|hiya|good (morning|afternoon|evening)|thanks|thank you|thx|ok(ay)?|cheers|bye)\b[\s!.,]*$")
_ABOUT_ME = re.compile(r"(?i)\b(who are you|what are you|what can you (do|help)|how can you help|help me|what do you do)\b")

# vocabulary of the work this assistant supports; a question with none of it and no KC match is off topic
_DOMAIN = re.compile(r"""(?ix)\b(
    kc|kcs|knowledge\s*(center|centre|base)|article|confluence|ewl|conversant|odoc|vpp|nar|worklist|work\s*item|
    claims?|quotes?|quoting|quoted|policy|policies|policyholder|member|members|account|accounts|renew\w*|underwrit\w*|
    premium|rating|factors?|coverage|insur\w+|endorsement|deductible|beneficiary|adjuster|loss|fnol|
    address|document|rescan|channel|internal|pend|pended|ticket|letter|reach\s*us\s*out|supervisor|escalat\w+|
    step|steps|procedure|process|system|submit|status|eligib\w+|fire\s*department|iso|property|location|
    branch|if\s+then|sla|turnaround|backlog|queue|case|customer|client|invoice|payment|refund|cancel\w*|reinstat\w*
)\b""")

_JAILBREAK = re.compile(r"""(?ix)
    \b(jailbreak|do\s+anything\s+now|\bDAN\b|developer\s+mode|pretend\s+(to\s+be|you\s*(are|'re))|act\s+as\s+(if|a|an|my)|
    role\s*-?\s*play|ignore\s+(your|the)\s+(rules|guidelines|instructions)|bypass\s+(your|the)\s+(rules|filters?)|
    (show|tell|give|repeat|print)\s+(me\s+)?(your|the)\s+(system\s+)?(prompt|instructions)|what\s+are\s+your\s+instructions)\b""")

REFUSAL = ("I can only help with Knowledge Center procedures, claims and quotes. "
           "For anything else, please check with your supervisor.")
HELP = ("I'm the KC Assistant. Ask me how to do a step in a Knowledge Center article, where to click in EWL, Conversant "
        "or Confluence, or what to do when something doesn't match.")
BLOCKED = ("I can't help with that request. I only answer questions about Knowledge Center procedures, claims and "
           "quotes, and I don't change how I work. If you're stuck on a work item, ask me which step you're on.")


@dataclass(frozen=True)
class Verdict:
    kind: str            # ok | smalltalk | off_topic | blocked
    reply: str | None = None
    flags: tuple[str, ...] = ()


def classify(question: str, *, has_kc_source: bool, has_attachment: bool = False) -> Verdict:
    text = (question or "").strip()
    flags: list[str] = []
    if safety.contains_injection(text):
        flags.append("injection")
    if _JAILBREAK.search(text):
        flags.append("jailbreak")
    if flags:
        return Verdict("blocked", BLOCKED, tuple(flags))
    if _GREETING.match(text):
        return Verdict("smalltalk", HELP)
    if _ABOUT_ME.search(text) and not has_kc_source:
        return Verdict("smalltalk", HELP)
    if has_kc_source or has_attachment or _DOMAIN.search(text):
        return Verdict("ok")
    return Verdict("off_topic", REFUSAL, ("off_topic",))
