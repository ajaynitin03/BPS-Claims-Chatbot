"""Read-only analysis tools: what-if simulation and side-by-side duplicate comparison. Nothing is persisted."""
from __future__ import annotations

import copy
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Applicant, Application
from app.services.rules.engine import run_workflow
from app.services.rules.facts import derive_facts, norm_text
from app.services.rules.registry import Registry
from app.services.underwriting.service import applicant_dict, build_fact_inputs

SECTIONS = ("territory", "exposure", "coverage", "prior_insurance", "loss_history", "risk", "declarations")


class SimulationError(ValueError):
    pass


def simulate(db: Session, app: Application, registry: Registry, changes: dict, ignore_documents: list[str],
             assume_documents_consistent: bool) -> dict:
    """Re-run the engine on a modified COPY of the facts. The application, runs and audit are untouched."""
    inputs = build_fact_inputs(db, app, registry)
    data = copy.deepcopy(inputs.data)
    for path, value in changes.items():
        section, _, key = path.partition(".")
        if section not in SECTIONS or not key.replace("_", "").isalnum():
            raise SimulationError(f"Field '{path}' cannot be simulated.")
        if value is None or value == "":
            data.get(section, {}).pop(key, None)
        else:
            data.setdefault(section, {})[key] = value
    inputs.data = data
    inputs.documents = [d for d in inputs.documents if d.doc_type not in ignore_documents]
    product = registry.products[app.product_line]
    if assume_documents_consistent:  # "what if the paperwork matched the new values?"
        for check in product.cross_checks + product.ownership_checks:
            section, _, key = check.app_fact.partition(".")
            if check.app_fact in changes and section in data:
                for d in inputs.documents:
                    if d.doc_type == check.doc_type:
                        d.fields = {**d.fields, check.doc_field: str(data[section].get(key))}
    facts = json.loads(json.dumps(derive_facts(inputs, product), default=str))
    result = run_workflow(registry.workflow, facts, app.product_line)
    return {
        "simulation": True, "final_status": result.final_status, "terminated_early": result.terminated_early,
        "termination_reason": result.termination_reason,
        "executions": [{"sequence": e.sequence, "scenario_id": e.scenario_id, "scenario_name": e.scenario_name,
                        "outcome": e.outcome, "rule_id": e.rule_id, "reason": e.reason} for e in result.executions],
    }


def duplicate_pairs(db: Session, app: Application, registry: Registry) -> list[dict]:
    from app.services.underwriting.service import current_facts

    derived = current_facts(db, app, registry)["derived"]
    out = []
    for kind, entries in (("exact", derived["exact_duplicates"]), ("potential", derived["potential_duplicates"])):
        for entry in entries:
            number = entry.split(" ", 1)[0]
            row = db.execute(select(Application, Applicant).join(Applicant)
                             .where(Application.application_number == number)).first()
            if not row:
                continue
            other, other_applicant = row
            mine, theirs = applicant_dict(app.applicant), applicant_dict(other_applicant)
            rows = [{"field": f"applicant.{k}", "this": mine[k], "other": theirs[k]} for k in mine]
            for section in SECTIONS[:4]:
                keys = sorted(set(app.data.get(section, {})) | set(other.data.get(section, {})))
                rows += [{"field": f"{section}.{k}", "this": app.data.get(section, {}).get(k),
                          "other": other.data.get(section, {}).get(k)} for k in keys]
            rows += [{"field": "channel", "this": app.channel, "other": other.channel},
                     {"field": "status", "this": app.status, "other": other.status}]
            for r in rows:
                r["same"] = norm_text(r["this"]) == norm_text(r["other"])
            out.append({"application_number": number, "kind": kind, "explanation": entry, "fields": rows})
    return out
