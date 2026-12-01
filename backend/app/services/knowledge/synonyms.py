"""Everyday words and the insurance words the guidance uses for them. A word matches if it or a partner appears."""
from __future__ import annotations

_GROUPS = [
    "error errors problem issue failure fails failed glitch interruption interruptions pauses stuck",
    "close closed complete completed finish finished finalise done", "check verify review confirm validate revalidate",
    "compare match matches matching mismatch differs different", "address location", "letter correspondence notice",
    "rescan rescanned rescanning rescans rescanning reindex", "ticket incident request raise",
    "renew renewal renewals renewed", "policy coverage", "member customer policyholder insured",
    "send submit provide upload", "open launch access go", "rate rating rates quote quoting",
    "paper papers paperwork document documents attachment", "late overdue deadline",
]

SYNONYMS: dict[str, set[str]] = {}
for _group in _GROUPS:
    _words = _group.split()
    for _word in _words:
        SYNONYMS.setdefault(_word, set()).update(w for w in _words if w != _word)


def partners(term: str) -> set[str]:
    return SYNONYMS.get(term, set())
