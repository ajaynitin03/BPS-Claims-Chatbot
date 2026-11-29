"""ORM -> JSON dictionaries."""
from __future__ import annotations

from app.models import (
    ApprovalRequest, AuditLog, Document, EvidenceRequest, HumanReview, Job, UnderwritingDecision, WorkflowRun,
)
from app.services.ai.safety import contains_injection
from app.services.governance import evidence_state


def iso(v):  # noqa: ANN001, ANN201
    if v is None:
        return None
    s = v.isoformat()
    # SQLite drops tzinfo; all timestamps are written in UTC
    return s + "Z" if hasattr(v, "hour") and v.tzinfo is None else s


def document(d: Document) -> dict:
    return {"document_ref": d.document_ref, "doc_type": d.doc_type, "filename": d.filename,
            "size_bytes": d.size_bytes, "readability": d.readability_score, "uploaded_by": d.uploaded_by,
            "uploaded_at": iso(d.uploaded_at), "sha256": d.sha256, "synthetic": d.is_synthetic,
            "content_type": d.content_type, "method": d.extraction_method, "scan_status": d.scan_status,
            "instruction_like_content": contains_injection(d.text_content),
            "extractions": [{"id": e.id, "field_name": e.field_name, "value": e.value, "confidence": e.confidence,
                             "method": e.method, "review_status": e.review_status, "reviewed_by": e.reviewed_by}
                            for e in sorted(d.extractions, key=lambda x: x.id)]}


def run(r: WorkflowRun) -> dict:
    return {"id": r.id, "application_version": r.application_version, "final_status": r.final_status,
            "terminated_early": r.terminated_early, "termination_reason": r.termination_reason,
            "triggered_by": r.triggered_by, "started_at": iso(r.started_at),
            "rule_config": {"version": r.rule_config.version, "hash": r.rule_config.content_hash,
                            "effective_date": iso(r.rule_config.effective_date)},
            "executions": [{
                "sequence": e.sequence, "scenario_id": e.scenario_id, "scenario_name": e.scenario_name,
                "outcome": e.outcome, "rule_id": e.rule_id, "rule_version": e.rule_version,
                "inputs_evaluated": e.inputs_evaluated, "evidence": e.evidence, "reason": e.reason,
                "missing_information": e.missing_information, "confidence": e.confidence,
                "next_destination": e.next_destination, "human_review_required": e.human_review_required,
                "executed_at": iso(e.executed_at), "duration_ms": e.duration_ms} for e in r.executions]}


def review(h: HumanReview) -> dict:
    return {"id": h.id, "action": h.action, "reason_code": h.reason_code, "comment": h.comment,
            "reviewer": h.reviewer, "reviewer_role": h.reviewer_role, "details": h.details,
            "created_at": iso(h.created_at), "run_id": h.run_id}


def decision(d: UnderwritingDecision) -> dict:
    return {"id": d.id, "source": d.decision_source, "decision": d.decision, "rationale": d.rationale,
            "decided_by": d.decided_by, "simulated": d.is_simulated, "created_at": iso(d.created_at),
            "run_id": d.run_id}


def audit(a: AuditLog) -> dict:
    return {"id": a.id, "actor": a.actor, "role": a.actor_role, "action": a.action, "entity_type": a.entity_type,
            "entity_ref": a.entity_ref, "previous_state": a.previous_state, "new_state": a.new_state,
            "reason": a.reason, "rule_config_hash": a.rule_config_hash, "ai_run_id": a.ai_run_id,
            "correlation_id": a.correlation_id, "created_at": iso(a.created_at), "entry_hash": a.entry_hash}


def approval(r: ApprovalRequest) -> dict:
    return {"id": r.id, "application_number": r.application.application_number, "action": r.action,
            "reason_code": r.reason_code, "comment": r.comment, "proposed_by": r.proposed_by,
            "proposed_at": iso(r.proposed_at), "status": r.status, "decided_by": r.decided_by,
            "decision_comment": r.decision_comment}


def evidence(r: EvidenceRequest) -> dict:
    return {"id": r.id, "application_number": r.application.application_number, "items": r.items,
            "requested_by": r.requested_by, "requested_at": iso(r.requested_at), "reminder_due": iso(r.reminder_due),
            "due_date": iso(r.due_date), "status": r.status, "state": evidence_state(r)}


def job(j: Job) -> dict:
    return {"id": j.id, "type": j.job_type, "status": j.status, "progress": j.progress, "total": j.total,
            "result": j.result, "error": j.error}
