"""Health, metadata, dashboard, copilot, knowledge, rules, jobs, audit and admin endpoints."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api import serializers as ser
from app.api.applications import get_application
from app.api.auth import set_cookie
from app.api.deps import ai_rate_limit, current_user, require_role
from app.core.config import get_settings
from app.db.session import SessionLocal, get_db
from app.models import (
    AIRun, APIUsageLog, Application, ApprovalRequest, AuditLog, Claim, EvidenceRequest, Job, KnowledgeChunk,
    KnowledgeDocument, RiskFlag, ScenarioExecution, User, WorkflowRun, utcnow,
)
from app.schemas.api import REASON_CODES, CopilotQuestion
from app.services import jobs
from app.services.ai.service import get_ai_service
from app.services.ai.tasks import answer_question
from app.services.audit import audit, verify_chain
from app.services.auth import issue_session
from app.services.documents.ocr import ocr_available
from app.services.governance import evidence_state, get_governance
from app.services.knowledge import consistency, vectors
from app.services.knowledge.retriever import FTSRetriever
from app.services.retention import purge
from app.services.rules.registry import get_registry
from app.services.synthetic.seed import reset_demo_data

public = APIRouter(prefix="/api")
router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
DESIGNATION = "SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES."


@public.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    r = get_registry()
    return {"status": "ok", "database": db.bind.dialect.name, "rule_config_hash": r.workflow_hash[:12],
            "knowledge_chunks": db.scalar(select(func.count(KnowledgeChunk.id)))}


@router.get("/health/ai")
def ai_health():
    return get_ai_service().status()


@router.get("/system")
def system():
    return {"ocr": ocr_available(), "vector_search": vectors.get_embedder() is not None,
            "malware_scan": get_settings().malware_scan, "ai": get_ai_service().status()}


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    s, r = get_settings(), get_registry()
    return {
        "org_name": s.org_name, "environment_label": s.environment_label,
        "designation": DESIGNATION.replace("USSA", s.org_name), "demo_only": s.demo_only, "reason_codes": REASON_CODES,
        "users": [{"username": u.username, "display_name": u.display_name, "role": u.role,
                   "authority_level": u.authority_level} for u in db.scalars(select(User).order_by(User.id))],
        "products": [{"product_line": p.product_line, "display_name": p.display_name, "form_fields": p.form_fields,
                      "required_documents": p.required_documents} for p in r.products.values()],
        "claim_types": [{"claim_type": c.claim_type, "display_name": c.display_name, "product_line": c.product_line,
                         "required_documents": c.required_documents} for c in r.claims.claim_types],
        "scenarios": [{"scenario_id": x.id, "name": x.name} for x in r.workflow.ordered()],
    }


@router.get("/rules")
def rules():
    """The live rule configuration, for the route map."""
    r = get_registry()
    return {"hash": r.workflow_hash, "version": r.workflow.workflow.version,
            "effective_date": r.workflow.workflow.effective_date.isoformat(),
            "final_status_rules": [f.model_dump() for f in r.workflow.workflow.final_status_rules],
            "scenarios": [{**s.model_dump(mode="json")} for s in r.workflow.ordered()],
            "governance": get_governance().model_dump(),
            "consistency": [f.__dict__ for f in consistency.check(r, get_settings().knowledge_dir)]}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    def grouped(col, model):  # noqa: ANN001, ANN202
        return {k: v for k, v in db.execute(select(col, func.count(model.id)).group_by(col)).all()}

    statuses = grouped(Application.status, Application)
    latest = select(func.max(WorkflowRun.id)).group_by(WorkflowRun.application_id)
    results = {k: v for k, v in db.execute(
        select(WorkflowRun.final_status, func.count(WorkflowRun.id)).where(WorkflowRun.id.in_(latest))
        .group_by(WorkflowRun.final_status)).all()}
    flow = [{"product": p, "result": s or "NOT_EVALUATED", "count": n} for p, s, n in db.execute(
        select(Application.product_line, WorkflowRun.final_status, func.count(Application.id))
        .outerjoin(WorkflowRun, (WorkflowRun.application_id == Application.id) & (WorkflowRun.id.in_(latest)))
        .group_by(Application.product_line, WorkflowRun.final_status)).all()]
    stations: dict[str, dict[str, int]] = {}
    for sid, outcome, n in db.execute(
            select(ScenarioExecution.scenario_id, ScenarioExecution.outcome, func.count(ScenarioExecution.id))
            .where(ScenarioExecution.run_id.in_(latest))
            .group_by(ScenarioExecution.scenario_id, ScenarioExecution.outcome)).all():
        stations.setdefault(sid, {})[outcome] = n
    today = utcnow().date()
    ageing = {"0-7": 0, "8-14": 0, "15-30": 0, "31+": 0}
    received = {(today - timedelta(days=i)).isoformat(): 0 for i in range(29, -1, -1)}
    for status, received_at in db.execute(select(Application.status, Application.received_at)).all():
        day = received_at.date().isoformat()
        if day in received:
            received[day] += 1
        if not status.startswith("HUMAN_APPROVED") and not status.startswith("HUMAN_DECLINED"):
            age = (today - received_at.date()).days
            ageing["0-7" if age <= 7 else "8-14" if age <= 14 else "15-30" if age <= 30 else "31+"] += 1
    sla = {"on_track": 0, "reminder_due": 0, "overdue": 0}
    for req in db.scalars(select(EvidenceRequest).where(EvidenceRequest.status == "open")):
        sla[evidence_state(req)] += 1
    return {
        "total_applications": db.scalar(select(func.count(Application.id))),
        "awaiting_processing": statuses.get("NEW", 0) + statuses.get("NEEDS_REEVALUATION", 0),
        "completed_evaluations": sum(results.values()),
        "human_review": statuses.get("HUMAN_REVIEW", 0) + statuses.get("HUMAN_DECLINE_REVIEW", 0),
        "awaiting_evidence": statuses.get("AWAITING_EVIDENCE", 0) + statuses.get("INFORMATION_REQUESTED", 0),
        "fast_track_pass": results.get("SIMULATED_FAST_TRACK_PASS", 0),
        "ready_for_underwriter": results.get("READY_FOR_UNDERWRITER", 0),
        "referrals": results.get("HUMAN_REVIEW", 0),
        "decline_review": results.get("HUMAN_DECLINE_REVIEW", 0),
        "pending_approvals": db.scalar(select(func.count(ApprovalRequest.id))
                                       .where(ApprovalRequest.status == "pending")),
        "open_flags": db.scalar(select(func.count(RiskFlag.id)).where(RiskFlag.status == "open")),
        "evidence_sla": sla, "flow": flow, "stations": stations, "ageing": ageing,
        "received_by_day": [{"day": k, "count": v} for k, v in received.items()],
        "by_status": statuses,
        "by_product": grouped(Application.product_line, Application),
        "claims_by_status": grouped(Claim.status, Claim),
        "total_claims": db.scalar(select(func.count(Claim.id))),
        "ai": {"runs": db.scalar(select(func.count(AIRun.id))),
               "cached": db.scalar(select(func.count(AIRun.id)).where(AIRun.cached.is_(True))),
               "external_calls": db.scalar(select(func.count(APIUsageLog.id))),
               "status": get_ai_service().status()},
        "recent_activity": [ser.audit(a) for a in db.scalars(
            select(AuditLog).where(AuditLog.actor != "batch.seed", AuditLog.action.not_in(["SIGNED_IN", "CHAT_MESSAGE"]))
            .order_by(AuditLog.id.desc()).limit(10))],
    }


@router.post("/copilot/ask", dependencies=[Depends(ai_rate_limit)])
def ask(body: CopilotQuestion, db: Session = Depends(get_db), user: User = Depends(current_user)):
    application = get_application(db, body.application_number) if body.application_number else None
    claim = None
    if body.claim_number:
        claim = db.scalar(select(Claim).where(Claim.claim_number == body.claim_number))
        if not claim:
            raise HTTPException(404, "Claim not found")
    out = answer_question(db, get_ai_service(), get_registry(), body.question, product_line=body.product_line,
                          application=application, claim=claim, requested_by=user.username)
    audit(db, actor=user.username, role=user.role, action="COPILOT_QUESTION",
          entity_type="application" if application else "claim" if claim else "knowledge",
          entity_ref=body.application_number or body.claim_number or "general",
          new={"question": body.question, "provider": out["provider"], "citations": out["citations"]},
          ai_run_id=out["ai_run_id"])
    db.commit()
    return out


@router.get("/knowledge")
def knowledge_list(db: Session = Depends(get_db)):
    docs = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.product_line, KnowledgeDocument.doc_id)).all()
    return [{"doc_id": d.doc_id, "version": d.version, "title": d.title, "product_line": d.product_line,
             "doc_type": d.doc_type, "source_type": d.source_type, "status": d.status,
             "effective_date": ser.iso(d.effective_date), "synthetic": d.is_synthetic, "chunks": len(d.chunks)}
            for d in docs]


@router.get("/knowledge/search")
def knowledge_search(q: str = Query(min_length=2, max_length=200), product_line: str | None = None,
                     include_superseded: bool = False, db: Session = Depends(get_db)):
    hits = FTSRetriever(get_settings().index_path).search(db, q, product_line=product_line, top_k=8,
                                                          include_superseded=include_superseded)
    return [h.to_dict() for h in hits]


@router.get("/knowledge/{doc_id}")
def knowledge_doc(doc_id: str, version: str | None = None, db: Session = Depends(get_db)):
    q = select(KnowledgeDocument).where(KnowledgeDocument.doc_id == doc_id)
    q = q.where(KnowledgeDocument.version == version) if version else q.where(KnowledgeDocument.status == "approved")
    d = db.scalar(q.order_by(KnowledgeDocument.effective_date.desc()))
    if not d:
        raise HTTPException(404, "Knowledge document not found")
    return {"doc_id": d.doc_id, "version": d.version, "title": d.title, "status": d.status,
            "source_type": d.source_type, "effective_date": ser.iso(d.effective_date),
            "sections": [{"chunk_id": c.chunk_id, "heading": c.heading_path, "text": c.text}
                         for c in sorted(d.chunks, key=lambda c: c.ordinal)]}


@router.post("/jobs/batch-evaluate", status_code=202)
def batch_evaluate(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return ser.job(jobs.enqueue(db, "batch_evaluate", user.username, user.role))


@router.get("/jobs/{job_id}")
def job_status(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return ser.job(job)


@router.get("/audit")
def audit_log(db: Session = Depends(get_db), entity_ref: str | None = Query(None, max_length=48),
              action: str | None = Query(None, max_length=64), actor: str | None = Query(None, max_length=64),
              include_seed: bool = False, page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100)):
    q = select(AuditLog)
    if entity_ref:
        q = q.where(AuditLog.entity_ref == entity_ref)
    if action:
        q = q.where(AuditLog.action == action)
    if actor:
        q = q.where(AuditLog.actor == actor)
    if not include_seed and not entity_ref:
        q = q.where(AuditLog.actor != "batch.seed")
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [ser.audit(a) for a in rows]}


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db)):
    return verify_chain(db)


@router.get("/ai-runs/{run_id}")
def ai_run(run_id: int, db: Session = Depends(get_db)):
    r = db.get(AIRun, run_id)
    if not r:
        raise HTTPException(404, "AI run not found")
    return {"id": r.id, "task": r.task, "provider": r.provider, "model": r.model, "prompt_version": r.prompt_version,
            "input_hash": r.input_hash, "case_ref": r.case_ref, "case_version": r.case_version,
            "retrieved_refs": r.retrieved_refs, "output": r.output, "validation_status": r.validation_status,
            "cached": r.cached, "error": r.error, "created_at": ser.iso(r.created_at)}


@router.post("/admin/retention-purge")
def retention_purge(db: Session = Depends(get_db), user: User = Depends(require_role("supervisor"))):
    out = purge(db)
    audit(db, actor=user.username, role=user.role, action="RETENTION_PURGE", entity_type="system",
          entity_ref="retention", new=out)
    db.commit()
    return out


@router.post("/admin/reset")
def reset(response: Response, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    username, role = user.username, user.role
    db.close()  # release this request's read locks: PostgreSQL would otherwise deadlock on DROP TABLE
    summary = reset_demo_data(actor=username, role=role)
    with SessionLocal() as db:  # the reset removed every session: sign the same person in again
        again = db.scalar(select(User).where(User.username == username))
        set_cookie(response, issue_session(db, again))
    return summary
