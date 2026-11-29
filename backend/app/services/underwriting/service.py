"""Underwriting workbench service: facts from DB -> deterministic engine -> persisted, replayable run."""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Applicant, Application, Document, RuleConfigVersion, ScenarioExecution, UnderwritingDecision, WorkflowRun,
    WorkflowTransition, utcnow,
)
from app.services.audit import audit
from app.services.documents.intake import effective_fields
from app.services.governance import CLOSED_STATUSES, close_evidence, expire_pending, pending_request
from app.services.rules.config_schema import WorkflowConfig
from app.services.rules.engine import ExecutionResult, run_workflow
from app.services.rules.facts import DocumentFacts, FactInputs, OtherApplication, derive_facts
from app.services.rules.registry import Registry
from app.services.synthetic.adapters import asset_key

class WorkflowError(ValueError):
    pass


def applicant_dict(a: Applicant) -> dict:
    return {"first_name": a.first_name, "last_name": a.last_name,
            "date_of_birth": a.date_of_birth.isoformat() if a.date_of_birth else None, "email": a.email,
            "phone": a.phone, "address_line": a.address_line, "city": a.city, "state": a.state,
            "postal_code": a.postal_code}


def build_fact_inputs(db: Session, app: Application, registry: Registry) -> FactInputs:
    docs = db.scalars(select(Document).options(selectinload(Document.extractions))
                      .where(Document.application_id == app.id).order_by(Document.id)
                      .execution_options(populate_existing=True)).all()
    doc_facts = []
    for d in docs:
        fields, conf = effective_fields(d)
        doc_facts.append(DocumentFacts(d.document_ref, d.doc_type, d.readability_score, fields, conf))
    cfg = registry.products[app.product_line]
    others = []
    rows = db.execute(select(Application, Applicant).join(Applicant).where(
        Application.product_line == app.product_line, Application.id != app.id)).all()
    for o, ap in rows:
        others.append(OtherApplication(
            o.application_number, o.product_line, ap.full_name,
            ap.date_of_birth.isoformat() if ap.date_of_birth else None, ap.address_line, asset_key(cfg, o.data)))
    return FactInputs(app.application_number, app.product_line, app.version, app.channel,
                      applicant_dict(app.applicant), app.data, doc_facts, others)


def outstanding_items(derived: dict) -> list[str]:
    """What an evidence request would ask the applicant for."""
    return (derived["missing_evidence_summary"] + [f"legible copy: {x}" for x in derived["illegible_documents"]]
            + [f"current copy: {x}" for x in derived["expired_documents"]]
            + [f"signed copy: {x}" for x in derived["unsigned_documents"]])


def current_facts(db: Session, app: Application, registry: Registry) -> dict:
    return derive_facts(build_fact_inputs(db, app, registry), registry.products[app.product_line])


def ensure_rule_version(db: Session, registry: Registry) -> RuleConfigVersion:
    meta = registry.workflow.workflow
    row = db.scalar(select(RuleConfigVersion).where(
        RuleConfigVersion.workflow_id == meta.id, RuleConfigVersion.content_hash == registry.workflow_hash))
    if row:
        return row
    row = RuleConfigVersion(workflow_id=meta.id, version=meta.version, effective_date=meta.effective_date,
                            content_hash=registry.workflow_hash, content=registry.workflow_raw,
                            is_synthetic=meta.synthetic)
    db.add(row)
    db.flush()
    return row


def _jsonable(obj):  # noqa: ANN001, ANN202
    return json.loads(json.dumps(obj, default=str))


def execute(db: Session, app: Application, registry: Registry, actor: str, role: str) -> WorkflowRun:
    if app.status in CLOSED_STATUSES:
        raise WorkflowError("This application has a recorded human decision; a supervisor must reopen it first.")
    if pending_request(db, app.id):
        raise WorkflowError("A decision is waiting for second approval; it must be approved or rejected first.")
    rule_version = ensure_rule_version(db, registry)
    facts = _jsonable(current_facts(db, app, registry))
    result = run_workflow(registry.workflow, facts, app.product_line)
    run = WorkflowRun(
        application_id=app.id, application_version=app.version, rule_config_version_id=rule_version.id,
        facts_snapshot=facts, final_status=result.final_status, terminated_early=result.terminated_early,
        termination_reason=result.termination_reason, triggered_by=actor, completed_at=utcnow())
    for e in result.executions:
        run.executions.append(ScenarioExecution(
            sequence=e.sequence, scenario_id=e.scenario_id, scenario_name=e.scenario_name, outcome=e.outcome,
            rule_id=e.rule_id, rule_version=e.rule_version, inputs_evaluated=_jsonable(e.inputs_evaluated),
            evidence=_jsonable(e.evidence), reason=e.reason, missing_information=_jsonable(e.missing_information),
            confidence=e.confidence, next_destination=e.next_destination,
            human_review_required=e.human_review_required, counts_in_run=e.counts_in_run,
            executed_at=e.executed_at, duration_ms=e.duration_ms))
    for t in result.transitions:
        run.transitions.append(WorkflowTransition(**t))
    db.add(run)
    db.flush()
    previous = app.status
    app.status = result.final_status
    derived = facts["derived"]
    if not (derived["missing_evidence_summary"] or derived["illegible_documents"] or derived["expired_documents"]
            or derived["unsigned_documents"]):
        close_evidence(db, app, "received")
    db.add(UnderwritingDecision(
        application_id=app.id, run_id=run.id, decision_source="system", decision=result.final_status,
        rationale=result.termination_reason or result.final_reason, decided_by="rules-engine"))
    audit(db, actor=actor, role=role, action="WORKFLOW_EXECUTED", entity_type="application",
          entity_ref=app.application_number, previous={"status": previous},
          new={"status": app.status, "run_id": run.id, "application_version": app.version,
               "terminated_early": result.terminated_early},
          rule_config_hash=rule_version.content_hash)
    return run


def replay(db: Session, run: WorkflowRun) -> dict:
    """Re-run the stored facts against the stored rule snapshot and compare every scenario result."""
    snapshot = run.rule_config.content
    config = WorkflowConfig.model_validate(snapshot["workflow"])
    product = run.facts_snapshot["application"]["product_line"]
    result = run_workflow(config, run.facts_snapshot, product)
    stored = {e.scenario_id: e for e in run.executions}
    differences = []
    for e in result.executions:
        s = stored[e.scenario_id]
        old = ExecutionResult(
            s.sequence, s.scenario_id, s.scenario_name, s.outcome, s.rule_id, s.rule_version, s.inputs_evaluated,
            s.evidence, s.reason, s.missing_information, s.confidence, s.next_destination,
            s.human_review_required).comparable()
        new = _jsonable(e.comparable())
        for key, value in new.items():
            if value != old[key]:
                differences.append({"scenario_id": e.scenario_id, "field": key, "stored": old[key], "replayed": value})
    if result.final_status != run.final_status:
        differences.append({"scenario_id": "FINAL", "field": "final_status", "stored": run.final_status,
                            "replayed": result.final_status})
    return {"reproducible": not differences, "run_id": run.id, "rule_config_hash": run.rule_config.content_hash,
            "differences": differences}


def mark_changed(db: Session, app: Application, actor: str, role: str, what: str) -> None:
    """Evidence or data changed: bump the version and flag any earlier evaluation as stale."""
    previous = {"status": app.status, "version": app.version}
    app.version += 1
    expire_pending(db, app)  # a pending approval was for the earlier version of the file
    if app.status not in CLOSED_STATUSES and app.status != "NEW":
        app.status = "NEEDS_REEVALUATION"
    audit(db, actor=actor, role=role, action=what, entity_type="application", entity_ref=app.application_number,
          previous=previous, new={"status": app.status, "version": app.version})
