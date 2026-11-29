"""Claims intelligence endpoints (triage and documentation only; no adjudication)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api import serializers as ser
from app.api.applications import read_upload, upload_result, validate_upload
from app.api.deps import ai_rate_limit, current_user
from app.db.session import get_db
from app.models import Claim, HumanReview, User
from app.schemas.api import ClaimCreate, ClaimReviewAction
from app.services.ai import safety
from app.services.ai.service import get_ai_service
from app.services.ai.tasks import summarise_claim
from app.services.audit import audit
from app.services.claims.service import UnknownClaimType, analyse, claim_config, claim_documents
from app.services.documents.intake import store_document
from app.services.integrations.adapters import MockOutlookAdapter, draft_as_dict
from app.services.rules.registry import get_registry

router = APIRouter(prefix="/api/claims", tags=["claims"], dependencies=[Depends(current_user)])


def _get(db: Session, number: str) -> Claim:
    c = db.scalar(select(Claim).where(Claim.claim_number == number))
    if not c:
        raise HTTPException(404, "Claim not found")
    return c


def _row(c: Claim) -> dict:
    return {"claim_number": c.claim_number, "policy_number": c.policy_number, "product_line": c.product_line,
            "claim_type": c.claim_type, "claimant_name": c.claimant_name, "loss_date": ser.iso(c.loss_date),
            "reported_at": ser.iso(c.reported_at), "status": c.status, "version": c.version,
            "synthetic": c.is_synthetic}


@router.get("")
def list_claims(db: Session = Depends(get_db), search: str | None = Query(None, max_length=64),
                product_line: str | None = None, status: str | None = None,
                page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    q = select(Claim)
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(func.lower(Claim.claim_number).like(like), func.lower(Claim.claimant_name).like(like)))
    if product_line:
        q = q.where(Claim.product_line == product_line)
    if status:
        q = q.where(Claim.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Claim.claim_number.like("CLM-DEMO%").desc(), Claim.reported_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_row(c) for c in rows]}


@router.post("", status_code=201)
def create_claim(body: ClaimCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not body.synthetic_attestation:
        raise HTTPException(400, "You must confirm the data is synthetic.")
    if safety.blocked_pii(f"{body.claimant_name} {body.data}"):
        raise HTTPException(400, "Input looks like real sensitive data; refused.")
    try:
        cfg = claim_config(get_registry(), body.claim_type)
    except UnknownClaimType as e:
        raise HTTPException(400, str(e)) from e
    data = dict(body.data)
    data.setdefault("loss_date", body.loss_date.isoformat())
    claim = Claim(claim_number=f"CLM-NEW-{uuid.uuid4().hex[:6].upper()}", policy_number=body.policy_number,
                  product_line=cfg.product_line, claim_type=cfg.claim_type, claimant_name=body.claimant_name,
                  loss_date=body.loss_date, data=data)
    db.add(claim)
    audit(db, actor=user.username, role=user.role, action="CLAIM_CREATED", entity_type="claim",
          entity_ref=claim.claim_number, new={"claim_type": cfg.claim_type})
    db.commit()
    return {"claim_number": claim.claim_number}


@router.get("/{number}")
def claim_detail(number: str, db: Session = Depends(get_db)):
    c = _get(db, number)
    analysis = analyse(db, c, get_registry())
    reviews = db.scalars(select(HumanReview).where(HumanReview.claim_id == c.id).order_by(HumanReview.id.desc())).all()
    return {**_row(c), "data": c.data, "analysis": analysis,
            "documents": [ser.document(d) for d in claim_documents(db, c)],
            "reviews": [ser.review(h) for h in reviews]}


@router.post("/{number}/documents", status_code=201)
async def upload(number: str, file: UploadFile = File(...), doc_type: str = Form("", max_length=48),
                 synthetic_attestation: bool = Form(False), db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    c = _get(db, number)
    data = await read_upload(file)
    parsed, scan_status = await run_in_threadpool(validate_upload, file.filename or "", data, synthetic_attestation)
    chosen = doc_type or parsed.detected_doc_type
    if not chosen or not chosen.replace("_", "").isalnum():
        raise HTTPException(400, "Could not determine the document type; please choose one.")
    doc = store_document(db, parsed=parsed, data=data, filename=file.filename or "document.txt",
                         doc_type=chosen, claim=c, uploaded_by=user.username, scan_status=scan_status)
    db.flush()
    previous = c.status
    c.version += 1
    c.status = analyse(db, c, get_registry())["suggested_triage_status"]
    audit(db, actor=user.username, role=user.role, action="CLAIM_DOCUMENT_UPLOADED", entity_type="claim",
          entity_ref=number, previous={"status": previous},
          new={"status": c.status, "document_ref": doc.document_ref, "doc_type": chosen})
    db.commit()
    return {**upload_result(doc, parsed), "status": c.status}


@router.post("/{number}/summary", dependencies=[Depends(ai_rate_limit)])
def summary(number: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = _get(db, number)
    res = summarise_claim(db, get_ai_service(), get_registry(), c, user.username)
    audit(db, actor=user.username, role=user.role, action="AI_SUMMARY", entity_type="claim", entity_ref=number,
          new={"provider": res.provider}, ai_run_id=res.ai_run_id)
    db.commit()
    return {**res.data, "provider": res.provider, "model": res.model, "cached": res.cached, "notice": res.notice,
            "ai_run_id": res.ai_run_id}


@router.post("/{number}/review")
def review(number: str, body: ClaimReviewAction, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = _get(db, number)
    previous = c.status
    details: dict = {}
    if body.action == "request_documents":
        a = analyse(db, c, get_registry())
        draft = MockOutlookAdapter().draft_evidence_request("claimant@example.com", number,
                                                            a["missing_documents"] or [body.comment])
        details["draft_message"] = draft_as_dict(draft)
        c.status = "DOCUMENTS_REQUESTED"
    elif body.action == "refer_to_adjuster":
        c.status = "WITH_HUMAN_ADJUSTER"
    db.add(HumanReview(claim_id=c.id, action=body.action, reason_code=body.reason_code, comment=body.comment,
                       details=details, reviewer=user.username, reviewer_role=user.role))
    audit(db, actor=user.username, role=user.role, action=f"CLAIM_{body.action.upper()}", entity_type="claim",
          entity_ref=number, previous={"status": previous}, new={"status": c.status},
          reason=f"{body.reason_code}: {body.comment}")
    db.commit()
    return {"status": c.status, **details}
