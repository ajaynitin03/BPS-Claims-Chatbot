"""The sixteen steps, explained for the processing team.

"How to do it" comes from the step playbook; limits, fields, documents and outcomes are rendered from the same
rule files the engine runs, so the guidance cannot disagree with the checks.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.services.rules.config_schema import ProductConfig, Scenario
from app.services.rules.registry import Registry

PLAYBOOK = "underwriting/step_playbook.md"
PRODUCTS = ("auto", "homeowners", "renters", "landlord", "life")
OUTCOME_WORDS = {"PASS": "pass", "REFER": "refer to a person", "FAIL": "adverse finding for human decline review",
                 "PENDING_EVIDENCE": "pending evidence (ask for what is missing; not adverse)"}
_OPS = {"lte": "{} or less", "lt": "below {}", "gte": "{} or more", "gt": "above {}", "eq": "{}", "ne": "not {}",
        "is_false": "no", "is_true": "yes"}
_NUMBER_WORDS = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                 "sixteen").split()
_ORDINALS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
             "fourteenth fifteenth sixteenth").split()
_N = r"(1[0-6]|0?[1-9]|" + "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True)) + r")"
_NUMBERED = re.compile(rf"(?i)\b(?:steps?|checks?|scenarios?|stage)\s*(?:number|no\.?|#)?\s*{_N}\b"
                       rf"((?:\s*(?:,|and|or|to|-|–|&)\s*{_N}\b)*)")
_CODE = re.compile(r"(?i)\bS(0[1-9]|1[0-6])\b")
_ORDINAL = re.compile(r"(?i)\b(" + "|".join(_ORDINALS) + r")\s+(?:step|check|scenario)\b|\b(1[0-6]|[1-9])(?:st|nd|rd|th)"
                      r"\s+(?:step|check|scenario)\b")
_ALL = re.compile(r"(?i)\b(all|list|what are|how many|overview of|every)\b.{0,30}\b(steps|checks|scenarios)\b|"
                  r"\b(16|sixteen)\s+(\w+\s+)?(steps|checks|scenarios)\b|\b(underwriting )?(process|workflow)\b")
# words that point at one step even when no number is given
_TOPICS = [
    (1, r"fast.?track"), (2, r"(missing|blank|empty) (application )?fields?|completeness"),
    (3, r"identity|\b(name|date of birth|dob)\b.{0,30}\b(match|mismatch|different|differs)|\bid (card|document)\b|\bon the id\b"),
    (4, r"eligib|commercial use|more than 4 units"), (5, r"territory|jurisdiction|unsupported state|out of state"),
    (6, r"exposure|\bvin\b|insured asset"), (7, r"ownership|insurable interest|registered (to|owner)|\bdeed\b"),
    (8, r"coverage (selection|choice|clash)|beneficiary shares?|liability limit"), (9, r"prior insurance|previous insur"),
    (10, r"(loss|claims?) history|previous claims?|prior (loss|claim)s?|past claims?"), (11, r"risk (information|questions?|fields?)"),
    (12, r"(expired|unsigned|illegible|unreadable|blurry|missing) (document|copy|scan|photo|licen[cs]e|id|lease|deed)|document validation"),
    (13, r"duplicate|submitted twice|same application"), (14, r"contradict|inconsisten|do(es)? ?n.t match the (document|registration)"),
    (15, r"referral|\brefer\b|authority (limit|level)|above the limit|too high"),
    (16, r"hand ?over|file readiness|ready for (the )?underwriter|final step|last step"),
]


@lru_cache
def _playbook(path: str, stamp: float) -> dict[int, str]:  # noqa: ARG001  (stamp: reload when the file changes)
    sections = re.split(r"(?m)^## Step (\d+): .*$", Path(path).read_text(encoding="utf-8"))
    return {int(sections[i]): sections[i + 1].strip() for i in range(1, len(sections), 2)}


def playbook() -> dict[int, str]:
    path = get_settings().knowledge_dir / PLAYBOOK
    return _playbook(str(path), path.stat().st_mtime) if path.exists() else {}


def _words(value: str) -> str:
    return value.split(".")[-1].replace("_", " ")


def _label(product: ProductConfig, path: str) -> str:
    return next((f["label"] for f in product.form_fields if f["path"] == path), _words(path))


def _fields(product: ProductConfig, paths: list[str]) -> str:
    return ", ".join(_label(product, p) for p in paths) or "none"


def _limits(product: ProductConfig, node) -> list[str]:  # noqa: ANN001
    """The product's own conditions inside a rule, ignoring the shared 'file is clean' ones."""
    if not isinstance(node, dict):
        return []
    if "all" in node:
        return [x for child in node["all"] for x in _limits(product, child)]
    fact = node.get("fact", "")
    if not fact or fact.startswith("derived."):
        return []
    value = node.get("value")
    shown = f"{value:,}" if isinstance(value, int) and not isinstance(value, bool) else str(value)
    return [f"{_label(product, fact)}: {_OPS.get(node['op'], '{}').format(shown)}"]


def _requirements(registry: Registry, scenario: Scenario, name: str) -> str:
    p = registry.products[name]
    n = scenario.sequence
    named = lambda checks: "; ".join(c.description for c in checks) or "no extra rules"  # noqa: E731
    compared = lambda checks: "; ".join(c.label for c in checks) or "nothing to compare"  # noqa: E731
    docs = ", ".join(_words(d) for d in p.required_documents)
    docs += "".join(f", plus {_words(c.doc_type)} when {'; '.join(_limits(p, c.when))}" for c in p.conditional_documents)
    if n == 1:
        rule = next((r for r in scenario.rules if r.products and name in r.products), None)
        return "clean file, and " + "; ".join(_limits(p, rule.when)) if rule else "no fast track"
    return {
        2: lambda: _fields(p, p.required_fields),
        3: lambda: f"document: {', '.join(map(_words, p.identity_documents))}; compare: {compared(p.identity_checks)}",
        4: lambda: named(p.eligibility_checks),
        5: lambda: f"fields: {_fields(p, p.territory_fields)}; supported states: {', '.join(p.supported_states)}",
        6: lambda: f"fields: {_fields(p, p.exposure_fields)}; refer if: {named(p.exposure_checks)}",
        7: lambda: f"document: {', '.join(map(_words, p.ownership_documents))}; compare: {compared(p.ownership_checks)}",
        8: lambda: f"flag if: {named(p.coverage_checks)}",
        9: lambda: _fields(p, p.prior_insurance_fields),
        10: lambda: _fields(p, p.loss_disclosure_fields),
        11: lambda: _fields(p, p.risk_fields),
        12: lambda: f"required documents: {docs}",
        13: lambda: ("same applicant and date of birth" + (f" with the same {_words(p.duplicate_asset_fact)}; or the same "
                     f"{_words(p.duplicate_asset_fact)} under another name" if p.duplicate_asset_fact else "")
                     + "; or a very similar name sharing date of birth or address"),
        14: lambda: f"compare: {compared(p.cross_checks)}",
        15: lambda: f"refer if: {named(p.referral_triggers)}; or any earlier step referred or was adverse",
        16: lambda: "adverse, then referral, then missing evidence, otherwise ready for the underwriter",
    }[n]()


def applies(scenario: Scenario, product: str | None) -> bool:
    return product is None or product in scenario.applies_to


def outcomes(scenario: Scenario) -> str:
    found = list(dict.fromkeys([r.outcome for r in scenario.rules] + [scenario.default.outcome]))
    if scenario.sequence == 1:
        return "met: fast-track pass and stop here; not met: continue to step 2 (not adverse)"
    text = ", ".join(OUTCOME_WORDS.get(o, o.lower()) for o in found)
    for outcome, transition in scenario.transitions.items():
        if transition.next:
            text += f". After {OUTCOME_WORDS.get(outcome, outcome).split(' for ')[0]}, go to step {int(transition.next[1:])}"
    return text


def step_text(registry: Registry, number: int, product: str | None = None) -> tuple[str, str]:
    """(title, full guidance) for one step."""
    scenario = next(s for s in registry.workflow.scenarios if s.sequence == number)
    lines = [playbook().get(number) or scenario.purpose, "", f"Possible results: {outcomes(scenario)}."]
    names = [product] if product else list(PRODUCTS)
    for name in names:
        label = f"For {name}" if not product else f"What applies to {name}"
        if applies(scenario, name):
            lines.append(f"{label}: {_requirements(registry, scenario, name)}.")
        else:
            lines.append(f"{label}: this step does not apply.")
    return f"Step {number}: {scenario.name}", "\n".join(lines)


def overview_text(registry: Registry, product: str | None = None) -> str:
    lines = []
    for s in sorted(registry.workflow.scenarios, key=lambda x: x.sequence):
        note = "" if applies(s, product) else f" (not needed for {product})"
        if product is None and len(s.applies_to) < len(PRODUCTS):
            note = f" (only {', '.join(s.applies_to)})"
        lines.append(f"{s.sequence}. {s.name}: {s.purpose}{note}")
    return "\n".join(lines)


def catalogue(registry: Registry, product: str | None = None) -> list[dict]:
    return [{"number": s.sequence, "id": s.id, "name": s.name, "purpose": s.purpose, "applies": applies(s, product),
             "needs": _requirements(registry, s, product) if product and applies(s, product) else None,
             "outcomes": outcomes(s)}
            for s in sorted(registry.workflow.scenarios, key=lambda x: x.sequence)]


def _value(token: str) -> int:
    token = token.lower()
    return _NUMBER_WORDS.index(token) + 1 if token in _NUMBER_WORDS else int(token)


def numbered_steps(text: str) -> list[int]:
    """Steps named by number: "step 7", "S07", "seventh check", "steps 8 to 11"."""
    found: list[int] = []
    for match in _NUMBERED.finditer(text):
        first = _value(match.group(1))
        found.append(first)
        previous = first
        for joiner, token in re.findall(rf"(?i)\s*(,|and|or|to|-|–|&)\s*{_N}\b", match.group(2) or ""):
            current = _value(token)
            if joiner.lower() in ("to", "-", "–") and current > previous:
                found += range(previous + 1, current)
            found.append(current)
            previous = current
    found += [int(n) for n in _CODE.findall(text)]
    for word, digits in _ORDINAL.findall(text):
        found.append(_ORDINALS.index(word.lower()) + 1 if word else int(digits))
    return list(dict.fromkeys(n for n in found if 1 <= n <= 16))


# phrasings that name the thing first ("the lease is unsigned", "3 claims in the last 3 years")
_MORE_TOPICS = [
    ((10, 15), r"\b(\d+|two|three|several|many)\s+(\w+\s+)?claims\b"),
    ((12,), r"\b(lease|licen[cs]e|registration|deed|document|id|form|copy|scan|photo)\b.{0,30}"
            r"\b(unsigned|not signed|expired|blurry|unreadable|illegible|missing)\b"),
]


def topic_steps(text: str) -> list[int]:
    found = [n for numbers, pattern in _MORE_TOPICS if re.search(pattern, text, re.I) for n in numbers]
    found += [n for n, pattern in _TOPICS if re.search(pattern, text, re.I)]
    return list(dict.fromkeys(found))[:3]


def wants_overview(text: str) -> bool:
    return bool(_ALL.search(text))
