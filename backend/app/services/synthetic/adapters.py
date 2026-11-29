"""Turns generator objects into engine inputs without a database (used by tests and evaluation)."""
from __future__ import annotations

from app.services.documents.parser import DETERMINISTIC_CONFIDENCE, parse_document
from app.services.rules.facts import DocumentFacts, FactInputs, OtherApplication
from app.services.rules.registry import Registry
from app.services.rules.conditions import _MISSING, resolve
from app.services.synthetic.generator import SynthApplication


def asset_key(product_cfg, data: dict) -> str | None:  # noqa: ANN001
    if not product_cfg.duplicate_asset_fact:
        return None
    v = resolve(data, product_cfg.duplicate_asset_fact)
    return None if v is _MISSING or v is None else str(v)


def to_fact_inputs(app: SynthApplication, others: list[SynthApplication], registry: Registry) -> FactInputs:
    docs = []
    for i, d in enumerate(app.documents):
        p = parse_document(d.filename, d.text.encode("utf-8"), 10_000_000)
        docs.append(DocumentFacts(f"{app.application_number}-D{i + 1}", d.doc_type, p.readability, p.fields,
                                  DETERMINISTIC_CONFIDENCE if p.fields else None))
    other = [OtherApplication(o.application_number, o.product_line,
                              f"{o.applicant['first_name']} {o.applicant['last_name']}",
                              o.applicant["date_of_birth"], o.applicant["address_line"],
                              asset_key(registry.products[o.product_line], o.data))
             for o in others if o.application_number != app.application_number]
    return FactInputs(app.application_number, app.product_line, 1, app.channel, app.applicant, app.data, docs, other)
