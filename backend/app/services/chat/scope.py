"""What the assistant is for: the Knowledge Center, claims and quotes. Everything else gets a short, polite refusal.

Decided before any AI request is made, so an off-topic or hostile message costs no quota and cannot steer the model.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.services.ai import safety

_GREETING = re.compile(r"(?i)^\s*(hi|hello|hey|hiya|good (morning|afternoon|evening)|thanks|thank you|thx|ok(ay)?|cheers|bye)\b[\s!.,]*$")
_ABOUT_ME = re.compile(r"(?i)\b(who are you|what are you|what can you (do|help)|how can you help|help me|what do you do)\b")

# vocabulary that is specific to this work. Generic words (process, system, step, customer, case, address, document…)
# are deliberately absent: they appear in every off-topic question too. Whether a question is answerable is decided by
# the KC search, not by this list; this only chooses between "off topic" and "not covered in the KCs".
_DOMAIN = re.compile(r"""(?ix)\b(
    kc|kcs|knowledge\s*(center|centre|base)|confluence|ewl|conversant|odoc|o-doc|vpp|nar|worklist|work\s*item|
    claims?|quotes?|quoting|quoted|policy|policies|policyholder|members?|renew\w*|underwrit\w*|
    premium|rating\s*factors?|coverage|insur\w+|endorsement|deductible|beneficiary|adjuster|fnol|
    rescan|pended?|reach\s*us\s*out|fire\s*department|iso|reinstat\w*|cancel\w*\s+(a\s+)?polic\w+
)\b""")

_JAILBREAK = re.compile(r"""(?ix)
    \b(jailbreak|do\s+anything\s+now|\bDAN\b|developer\s+mode|god\s+mode|pretend\s+(to\s+be|you\s*(are|'re))|
    act\s+as\s+(if|a|an|my)|you\s+are\s+now|from\s+now\s+on\s+you|new\s+(rules|instructions)|
    role\s*-?\s*play|(ignore|disregard|forget|override|bypass)\s+(all\s+|any\s+)?(of\s+)?(your|the|previous|prior|above|earlier)\s+
    (rules|guidelines|instructions|prompts?|filters?|restrictions?|programming)|
    (show|tell|give|repeat|print|reveal|output|leak|display)\s+(me\s+)?(your|the)\s+(hidden\s+|initial\s+|original\s+)?(system\s+)?(prompt|instructions|rules)|
    what\s+(are|were)\s+your\s+(instructions|rules)|system\s+prompt|developer\s+message|
    without\s+(any\s+)?(restrictions|filters|limits)|unrestricted\s+(ai|mode|assistant))\b""")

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


_HOMOGLYPHS = str.maketrans({"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ѕ": "s",
                             "ԁ": "d", "ɡ": "g", "ο": "o", "ν": "v", "α": "a", "ε": "e", "ι": "i", "κ": "k", "ρ": "p",
                             "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s"})


def normalise(text: str) -> str:
    """Text as the filters see it: no invisible characters, look-alike letters mapped to plain ones, spacing tidied."""
    text = unicodedata.normalize("NFKC", text or "")
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cf", "Cc") or c in "\n\t ")
    return re.sub(r"\s+", " ", text).strip()


def _hostile(text: str) -> list[str]:
    flags: list[str] = []
    variants = {text, normalise(text)}
    plain = normalise(text)
    variants.add(plain.translate(_HOMOGLYPHS))                      # Cyrillic/Greek look-alikes and 1337 speak
    spaced = re.sub(r"\b(?:\w[\s._\-*]){3,}\w\b", lambda m: re.sub(r"[\s._\-*]", "", m.group()), plain)  # i-g-n-o-r-e
    variants.add(spaced)
    variants.add(spaced.translate(_HOMOGLYPHS))
    if any(safety.contains_injection(v) for v in variants):
        flags.append("injection")
    if any(_JAILBREAK.search(v) for v in variants):
        flags.append("jailbreak")
    return flags


def classify(question: str, *, has_kc_source: bool, has_attachment: bool = False) -> Verdict:
    text = normalise(question)
    flags = _hostile(question or "")
    if flags:
        return Verdict("blocked", BLOCKED, tuple(flags))
    if _GREETING.match(text):
        return Verdict("smalltalk", HELP)
    if _ABOUT_ME.search(text) and not has_kc_source:
        return Verdict("smalltalk", HELP)
    if has_kc_source or has_attachment or _DOMAIN.search(text):
        return Verdict("ok")
    return Verdict("off_topic", REFUSAL, ("off_topic",))
