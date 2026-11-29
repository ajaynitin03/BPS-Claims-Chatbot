"""Drift check: every threshold in the rule configuration must be stated in the knowledge base.

It reads the thresholds FROM the configuration, so changing a rule without updating the documents fails the check.
It checks that figures are present, not that every sentence is right: prose still needs human review.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.services.rules.registry import Registry


@dataclass
class Finding:
    source: str
    fact: str
    value: int
    documents: str
    present: bool


def _forms(value: int) -> list[str]:
    forms = [f"{value:,}", str(value)] if value >= 1000 else [str(value)]
    if value >= 1000 and value % 1000 == 0:
        forms.append(f"{value // 1000}/")  # liability triples such as 25/50/25
        forms.append(f"/{value // 1000}")
    return forms


def _leaves(cond: dict):  # noqa: ANN202
    for key in ("all", "any"):
        if key in cond:
            for c in cond[key]:
                yield from _leaves(c)
            return
    if "not" in cond:
        yield from _leaves(cond["not"])
        return
    value = cond.get("value")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 1 \
            and not cond["fact"].startswith(("derived.", "run.")):
        yield cond["fact"], int(value)


def check(registry: Registry, knowledge_dir: Path) -> list[Finding]:
    def corpus(product: str) -> str:
        files = list((knowledge_dir / "products" / product).glob("*.md"))
        files += list((knowledge_dir / "underwriting").glob("*.md"))
        return "\n".join(f.read_text(encoding="utf-8") for f in files if "_v1_0" not in f.name)

    findings: list[Finding] = []
    s01 = registry.workflow.by_id()[registry.workflow.workflow.start]
    for product, cfg in registry.products.items():
        text = corpus(product)
        sources = [(f"{r.rule_id}", r.when) for r in s01.rules if r.products and product in r.products]
        sources += [(c.id, c.violation) for c in cfg.referral_triggers + cfg.eligibility_checks + cfg.coverage_checks]
        for source, cond in sources:
            for fact, value in _leaves(cond):
                if fact.startswith("coverage.beneficiary"):
                    value = int(value)
                findings.append(Finding(source, fact, value, f"products/{product} + underwriting",
                                        any(f in text for f in _forms(value))))
    return findings
