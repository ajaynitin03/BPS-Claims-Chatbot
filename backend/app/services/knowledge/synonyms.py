"""Everyday words and the insurance words the guidance uses for them. A word matches if it or a partner appears."""
from __future__ import annotations

_GROUPS = [
    "car vehicle auto motor motorbike", "stolen theft stole nicked burglary burgled broke",
    "tenant renter lessee", "house home dwelling property", "flat apartment unit",
    "excess deductible", "die died death passed deceased", "paper papers paperwork document documents",
    "licence license", "windscreen windshield glass", "pay paid payment payout settlement",
    "owner landlord", "hotel accommodation lodging", "unliveable uninhabitable",
    "hurt injured injury injuries", "police officer", "pipe leak burst water", "money benefit beneficiary",
    "quick fast express", "blurry illegible unreadable legible", "senior referral referred underwriter",
    "broken damaged damage wrecked", "send submit provide upload", "late overdue deadline window follow",
]

SYNONYMS: dict[str, set[str]] = {}
for _group in _GROUPS:
    _words = _group.split()
    for _word in _words:
        SYNONYMS.setdefault(_word, set()).update(w for w in _words if w != _word)


def partners(term: str) -> set[str]:
    return SYNONYMS.get(term, set())
