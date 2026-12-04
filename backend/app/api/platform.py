"""Health, metadata, knowledge, audit and admin endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api import serializers as ser
from app.api.auth import set_cookie
from app.api.deps import current_user, require_role
from app.core.config import get_settings
from app.db.session import SessionLocal, get_db
from app.models import AIRun, AuditLog, KnowledgeChunk, KnowledgeDocument, User
from app.services.ai.service import get_ai_service
from app.services.audit import audit, verify_chain
from app.services.auth import issue_session
from app.services.documents.ocr import ocr_available
from app.services.knowledge import vectors
from app.services.knowledge.retriever import FTSRetriever
from app.services.retention import purge
from app.services.synthetic.seed import reset_demo_data

public = APIRouter(prefix="/api")
router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
DESIGNATION = "SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES."


@public.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": db.bind.dialect.name,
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
    s = get_settings()
    return {
        "org_name": s.org_name, "environment_label": s.environment_label,
        "designation": DESIGNATION.replace("USSA", s.org_name), "demo_only": s.demo_only,
        "users": [{"username": u.username, "display_name": u.display_name, "role": u.role}
                  for u in db.scalars(select(User).order_by(User.id))],
    }


@router.get("/knowledge")
def knowledge_list(db: Session = Depends(get_db)):
    docs = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.doc_id)).all()
    return [{"doc_id": d.doc_id, "version": d.version, "title": d.title, "product_line": d.product_line,
             "doc_type": d.doc_type, "source_type": d.source_type, "status": d.status,
             "effective_date": ser.iso(d.effective_date), "synthetic": d.is_synthetic, "chunks": len(d.chunks),
             "structured": d.path.endswith(".kc.yaml")}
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


@router.get("/audit")
def audit_log(user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db), entity_ref: str | None = Query(None, max_length=48),
              action: str | None = Query(None, max_length=64), actor: str | None = Query(None, max_length=64),
              page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100)):
    q = select(AuditLog)
    if user.role != "admin":
        # who asked what is shown to supervisors through Insights (themes first, names on an audited request)
        if action == "CHAT_QUESTION":
            raise HTTPException(403, "Individual questions are available to admins only. Use Insights.")
        q = q.where(AuditLog.action != "CHAT_QUESTION")
    if entity_ref:
        q = q.where(AuditLog.entity_ref == entity_ref)
    if action:
        q = q.where(AuditLog.action == action)
    if actor:
        q = q.where(AuditLog.actor == actor)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [ser.audit(a) for a in rows]}


@router.get("/audit/verify", dependencies=[Depends(require_role("supervisor"))])
def audit_verify(db: Session = Depends(get_db)):
    return verify_chain(db)


@router.get("/ai-runs/{run_id}", dependencies=[Depends(require_role("supervisor"))])
def ai_run(run_id: int, db: Session = Depends(get_db)):
    r = db.get(AIRun, run_id)
    if not r:
        raise HTTPException(404, "AI run not found")
    return {"id": r.id, "task": r.task, "provider": r.provider, "model": r.model, "prompt_version": r.prompt_version,
            "input_hash": r.input_hash, "retrieved_refs": r.retrieved_refs, "output": r.output, "validation_status": r.validation_status,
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
