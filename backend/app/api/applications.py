"""Underwriting workbench endpoints."""
from __future__ import annotations

import copy
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api import serializers as ser
from app.api.deps import ai_rate_limit, current_user, ensure_role
from app.core.config import get_settings
from app.db.session import get_db
from app.models import (
    Applicant, Application, ApprovalRequest, Document, DocumentExtraction, EvidenceRequest, HumanReview,
    ScenarioExecution, UnderwritingDecision, User, WorkflowRun, utcnow,
)
from app.schemas.api import (
    ApplicationCreate, ApprovalDecision, ExtractionReview, FieldCorrection, ReviewAction, SimulationRequest,
)
from app.services import governance
from app.services.ai import safety
from app.services.ai.service import get_ai_service
from app.services.ai.tasks import (
    ai_extract, draft_review_note, explain_scenario, latest_run, second_look, summarise_application,
)
from app.services.audit import audit
from app.services.documents.intake import effective_fields, store_document
from app.services.documents.parser import DocumentRejected, parse_document
from app.services.documents.scan import MalwareDetected, ScanUnavailable, scan_bytes
from app.services.integrations.adapters import MockOutlookAdapter, draft_as_dict
from app.services.rules.registry import get_registry
from app.services.underwriting.analysis import SimulationError, duplicate_pairs, simulate
from app.services.underwriting.service import (
    CLOSED_STATUSES, WorkflowError, current_facts, execute, mark_changed, replay, outstanding_items,
)

router = APIRouter(prefix="/api", tags=["underwriting"], dependencies=[Depends(current_user)])
OPEN_QUEUE = ("HUMAN_REVIEW", "HUMAN_DECLINE_REVIEW", "READY_FOR_UNDERWRITER", "PENDING_SECOND_APPROVAL")


def get_application(db: Session, number: str) -> Application:
    app = db.scalar(select(Application).options(selectinload(Application.applicant),
                                                selectinload(Application.documents).selectinload(Document.extractions))
                    .where(Application.application_number == number).execution_options(populate_existing=True))
    if not app:
        raise HTTPException(404, "Application not found")
    return app


def _age_days(app: Application) -> int:
    return max(0, (utcnow().date() - app.received_at.date()).days)


def _row(app: Application) -> dict:
    return {"application_number": app.application_number, "applicant_name": app.applicant.full_name,
            "product_line": app.product_line, "status": app.status, "priority": app.priority, "channel": app.channel,
            "received_at": ser.iso(app.received_at), "age_days": _age_days(app), "version": app.version,
            "synthetic": app.is_synthetic}


@router.get("/applications")
def list_applications(
    db: Session = Depends(get_db), search: str | None = Query(None, max_length=64),
    product_line: str | None = None, status: str | None = None, priority: str | None = None,
    scenario: str | None = Query(None, pattern=r"^S\d{2}$"), outcome: str | None = None,
    received_from: date | None = None, received_to: date | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200),
):
    q = select(Application).join(Applicant).options(selectinload(Application.applicant))
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(func.lower(Application.application_number).like(like),
                        func.lower(Applicant.first_name + " " + Applicant.last_name).like(like)))
    for column, value in ((Application.product_line, product_line), (Application.status, status),
                          (Application.priority, priority)):
        if value:
            q = q.where(column == value)
    if received_from:
        q = q.where(func.date(Application.received_at) >= received_from.isoformat())
    if received_to:
        q = q.where(func.date(Application.received_at) <= received_to.isoformat())
    if scenario and outcome:  # filter on each application's LATEST run
        latest = select(func.max(WorkflowRun.id)).group_by(WorkflowRun.application_id)
        q = q.where(Application.id.in_(
            select(WorkflowRun.application_id).join(ScenarioExecution).where(
                WorkflowRun.id.in_(latest), ScenarioExecution.scenario_id == scenario,
                ScenarioExecution.outcome == outcome)))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Application.application_number.like("APP-DEMO%").desc(),
                                 Application.received_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_row(a) for a in rows]}


@router.post("/applications", status_code=201)
def create_application(body: ApplicationCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not body.synthetic_attestation:
        raise HTTPException(400, "You must confirm the data is synthetic. Real data is not permitted.")
    blocked = safety.blocked_pii(f"{body.applicant.model_dump()} {body.data}")
    if blocked:
        raise HTTPException(400, f"Input looks like real sensitive data ({', '.join(blocked)}); refused.")
    allowed = {"territory", "exposure", "coverage", "prior_insurance", "loss_history", "risk", "declarations"}
    if set(body.data) - allowed or not all(isinstance(v, dict) for v in body.data.values()):
        raise HTTPException(400, f"data may only contain these sections: {sorted(allowed)}")
    suffix = uuid.uuid4().hex[:6].upper()
    applicant = Applicant(applicant_ref=f"SYN-APL-{suffix}", **body.applicant.model_dump())
    app = Application(application_number=f"APP-NEW-{suffix}", applicant=applicant, product_line=body.product_line,
                      priority=body.priority, data=body.data, channel="workbench")
    db.add(app)
    db.flush()
    audit(db, actor=user.username, role=user.role, action="APPLICATION_CREATED", entity_type="application",
          entity_ref=app.application_number, new={"product_line": app.product_line, "status": app.status})
    db.commit()
    return {"application_number": app.application_number}


@router.get("/applications/{number}")
def application_detail(number: str, db: Session = Depends(get_db)):
    app = get_application(db, number)
    registry = get_registry()
    facts = current_facts(db, app, registry)
    d = facts["derived"]
    runs = db.scalars(select(WorkflowRun).where(WorkflowRun.application_id == app.id)
                      .order_by(WorkflowRun.id.desc())).all()
    reviews = db.scalars(select(HumanReview).where(HumanReview.application_id == app.id)
                         .order_by(HumanReview.id.desc())).all()
    decisions = db.scalars(select(UnderwritingDecision).where(UnderwritingDecision.application_id == app.id)
                           .order_by(UnderwritingDecision.id.desc())).all()
    evidence = db.scalars(select(EvidenceRequest).where(EvidenceRequest.application_id == app.id)
                          .order_by(EvidenceRequest.id.desc())).all()
    pending = governance.pending_request(db, app.id)
    current = bool(runs) and runs[0].application_version == app.version
    authority = None
    if current and app.status not in CLOSED_STATUSES:
        authority = {a: dict(zip(("level", "two_person"), governance.requirements_for(a, runs[0].final_status)))
                     for a in ("approve_simulated", "decline_simulated")}
    a = app.applicant
    return {
        **_row(app),
        "applicant": {"applicant_ref": a.applicant_ref, "name": a.full_name, "first_name": a.first_name,
                      "last_name": a.last_name, "date_of_birth": ser.iso(a.date_of_birth), "email": a.email,
                      "phone": a.phone, "address_line": a.address_line, "city": a.city, "state": a.state,
                      "postal_code": a.postal_code},
        "product_name": registry.products[app.product_line].display_name,
        "data": app.data,
        "documents": [ser.document(x) for x in sorted(app.documents, key=lambda x: x.id)],
        "checks": {
            "missing_fields": d["missing_required_fields"], "missing_documents": d["missing_documents"],
            "illegible_documents": d["illegible_documents"],
            "expired_or_unsigned": d["expired_documents"] + d["unsigned_documents"],
            "required_documents": d["required_documents"],
            "contradictions": d["contradictions"] + d["identity_mismatches"] + d["ownership_mismatches"],
            "duplicates": d["all_duplicates"], "coverage_issues": d["coverage_violations"],
            "referral_triggers": d["referral_triggers"] + d["eligibility_violations"] + d["exposure_issues"]},
        "latest_run": ser.run(runs[0]) if runs else None,
        "run_is_current": current,
        "runs": [{"id": r.id, "final_status": r.final_status, "application_version": r.application_version,
                  "started_at": ser.iso(r.started_at), "triggered_by": r.triggered_by,
                  "rule_hash": r.rule_config.content_hash[:12]} for r in runs],
        "reviews": [ser.review(h) for h in reviews],
        "decisions": [ser.decision(x) for x in decisions],
        "pending_approval": ser.approval(pending) if pending else None,
        "authority": authority,
        "evidence_requests": [ser.evidence(e) for e in evidence],
        "form_fields": registry.products[app.product_line].form_fields,
        "catalogue": [{"scenario_id": s.id, "sequence": s.sequence, "name": s.name, "purpose": s.purpose,
                       "applies": app.product_line in s.applies_to} for s in registry.workflow.ordered()],
    }


@router.post("/applications/{number}/run")
def run_application(number: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    app = get_application(db, number)
    try:
        run = execute(db, app, get_registry(), user.username, user.role)
    except WorkflowError as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    db.refresh(run)
    return ser.run(run)


@router.post("/runs/{run_id}/replay")
def replay_run(run_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    run = db.get(WorkflowRun, run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    result = replay(db, run)
    app = db.get(Application, run.application_id)
    audit(db, actor=user.username, role=user.role, action="RUN_REPLAYED", entity_type="application",
          entity_ref=app.application_number, new={"run_id": run_id, "reproducible": result["reproducible"]},
          rule_config_hash=run.rule_config.content_hash)
    db.commit()
    return result


@router.post("/applications/{number}/simulate")
def simulate_application(number: str, body: SimulationRequest, db: Session = Depends(get_db)):
    app = get_application(db, number)
    try:
        return simulate(db, app, get_registry(), body.changes, body.ignore_documents, body.assume_documents_consistent)
    except SimulationError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/applications/{number}/duplicates")
def duplicates(number: str, db: Session = Depends(get_db)):
    return {"pairs": duplicate_pairs(db, get_application(db, number), get_registry())}


@router.patch("/applications/{number}/fields")
def correct_field(number: str, body: FieldCorrection, db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    app = get_application(db, number)
    if app.status in CLOSED_STATUSES:
        raise HTTPException(409, "Application is closed; reopen it first.")
    section, key = body.path.split(".")
    data = copy.deepcopy(app.data)
    previous = data.get(section, {}).get(key)
    data.setdefault(section, {})[key] = body.value
    app.data = data
    db.add(HumanReview(application_id=app.id, action="correct_field", reason_code=body.reason_code,
                       comment=body.comment, reviewer=user.username, reviewer_role=user.role,
                       details={"path": body.path, "previous": previous, "new": body.value}))
    mark_changed(db, app, user.username, user.role, "FIELD_CORRECTED")
    db.commit()
    return {"version": app.version, "status": app.status}


async def read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds the {limit // (1024 * 1024)} MB limit.")
    return data


def validate_upload(filename: str, data: bytes, synthetic_attestation: bool):  # noqa: ANN201
    """Scan, parse and screen an upload. Runs in a worker thread (OCR needs one)."""
    if not synthetic_attestation:
        raise HTTPException(400, "Confirm the document is synthetic. Real documents are not permitted.")
    suffix = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    try:
        parsed = parse_document(filename, data, get_settings().max_upload_bytes)
        scan_status = scan_bytes(data, suffix)
    except (DocumentRejected, MalwareDetected, ScanUnavailable) as e:
        raise HTTPException(400, str(e)) from e
    blocked = safety.blocked_pii(parsed.text)
    if blocked:
        raise HTTPException(400, f"Document appears to contain real sensitive data ({', '.join(blocked)}); refused.")
    return parsed, scan_status


def upload_result(doc: Document, parsed) -> dict:  # noqa: ANN001
    return {"document_ref": doc.document_ref, "doc_type": doc.doc_type, "readability": doc.readability_score,
            "fields": parsed.fields, "method": parsed.method, "scan_status": doc.scan_status,
            "instruction_like_content": safety.contains_injection(parsed.text)}


@router.post("/applications/{number}/documents", status_code=201)
async def upload_document(number: str, file: UploadFile = File(...), doc_type: str = Form("", max_length=48),
                          synthetic_attestation: bool = Form(False), db: Session = Depends(get_db),
                          user: User = Depends(current_user)):
    app = get_application(db, number)
    if app.status in CLOSED_STATUSES:
        raise HTTPException(409, "Application is closed; reopen it first.")
    data = await read_upload(file)
    parsed, scan_status = await run_in_threadpool(validate_upload, file.filename or "", data, synthetic_attestation)
    chosen = doc_type or parsed.detected_doc_type
    if not chosen or not chosen.replace("_", "").isalnum():
        raise HTTPException(400, "Could not determine the document type; please choose one.")
    doc = store_document(db, parsed=parsed, data=data, filename=file.filename or "document.txt",
                         doc_type=chosen, application=app, uploaded_by=user.username, scan_status=scan_status)
    mark_changed(db, app, user.username, user.role, "DOCUMENT_UPLOADED")
    db.commit()
    return upload_result(doc, parsed)


def _document(db: Session, ref: str) -> Document:
    doc = db.scalar(select(Document).options(selectinload(Document.extractions)).where(Document.document_ref == ref))
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@router.get("/documents/{ref}")
def document_content(ref: str, db: Session = Depends(get_db)):
    doc = _document(db, ref)
    return {**ser.document(doc), "text": doc.text_content}  # rendered as plain text by the UI


@router.get("/documents/{ref}/file")
def document_file(ref: str, db: Session = Depends(get_db)):
    doc = _document(db, ref)
    path = get_settings().storage_dir / doc.storage_path
    if not path.exists():
        raise HTTPException(404, "File not found")
    inline = doc.content_type.startswith("image/")
    return FileResponse(path, media_type=doc.content_type, filename=doc.filename,
                        content_disposition_type="inline" if inline else "attachment",
                        headers={"Content-Security-Policy": "default-src 'none'; sandbox"})


@router.post("/documents/{ref}/ai-extract", dependencies=[Depends(ai_rate_limit)])
def extract_with_ai(ref: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = _document(db, ref)
    owner = doc.application or doc.claim
    case_ref = doc.application.application_number if doc.application else doc.claim.claim_number
    res = ai_extract(db, get_ai_service(), doc.text_content, case_ref, owner.version, user.username)
    existing, _ = effective_fields(doc)
    comparison = [{**f, "current_value": existing.get(f["name"]),
                   "agrees": existing.get(f["name"]) is not None and existing[f["name"]].strip() == f["value"].strip()}
                  for f in res.data["fields"]]
    added = 0
    if res.provider == "gemini":  # only genuinely new AI fields are stored, low confidence, pending review
        for f in comparison:
            if f["current_value"] is None and not any(e.field_name == f["name"] for e in doc.extractions):
                db.add(DocumentExtraction(document_id=doc.id, field_name=f["name"][:64], value=f["value"],
                                          confidence=0.8, method="ai_extraction", ai_run_id=res.ai_run_id))
                added += 1
    audit(db, actor=user.username, role=user.role, action="AI_EXTRACTION", entity_type="document", entity_ref=ref,
          new={"provider": res.provider, "fields_added": added}, ai_run_id=res.ai_run_id)
    db.commit()
    return {"provider": res.provider, "model": res.model, "notice": res.notice, "fields": comparison,
            "fields_added_for_review": added}


@router.post("/extractions/{extraction_id}/review")
def review_extraction(extraction_id: int, body: ExtractionReview, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    ex = db.get(DocumentExtraction, extraction_id)
    if not ex:
        raise HTTPException(404, "Extraction not found")
    doc = ex.document
    previous = {"value": ex.value, "review_status": ex.review_status}
    if body.action == "correct":
        if body.value is None or len(body.comment) < 3:
            raise HTTPException(400, "A corrected value and a comment are required.")
        ex.review_status = "corrected"
        db.add(DocumentExtraction(document_id=doc.id, field_name=ex.field_name, value=body.value, confidence=1.0,
                                  method="human_correction", review_status="accepted", reviewed_by=user.username))
    else:
        ex.review_status = "accepted" if body.action == "accept" else "rejected"
    ex.reviewed_by = user.username
    app, claim = doc.application, doc.claim
    db.add(HumanReview(application_id=app.id if app else None, claim_id=claim.id if claim else None,
                       action=f"extraction_{body.action}", reason_code=body.reason_code,
                       comment=body.comment or f"{body.action} {ex.field_name}", reviewer=user.username,
                       reviewer_role=user.role,
                       details={"document_ref": doc.document_ref, "field": ex.field_name, "previous": previous,
                                "new_value": body.value}))
    if body.action != "accept":
        if app:
            mark_changed(db, app, user.username, user.role, f"EXTRACTION_{body.action.upper()}")
        else:
            claim.version += 1
    audit(db, actor=user.username, role=user.role, action=f"EXTRACTION_{body.action.upper()}_FIELD",
          entity_type="document", entity_ref=doc.document_ref, previous=previous,
          new={"field": ex.field_name, "value": body.value or ex.value}, reason=body.comment or None)
    db.commit()
    return {"ok": True}


def _ai_response(db: Session, user: User, number: str, action: str, res) -> dict:  # noqa: ANN001
    audit(db, actor=user.username, role=user.role, action=action, entity_type="application", entity_ref=number,
          new={"provider": res.provider}, ai_run_id=res.ai_run_id)
    db.commit()
    return {**res.data, "provider": res.provider, "model": res.model, "cached": res.cached, "notice": res.notice,
            "ai_run_id": res.ai_run_id}


@router.post("/applications/{number}/summary", dependencies=[Depends(ai_rate_limit)])
def application_summary(number: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    app = get_application(db, number)
    res = summarise_application(db, get_ai_service(), get_registry(), app, user.username)
    return _ai_response(db, user, number, "AI_SUMMARY", res)


@router.post("/applications/{number}/second-look", dependencies=[Depends(ai_rate_limit)])
def application_second_look(number: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    app = get_application(db, number)
    res = second_look(db, get_ai_service(), get_registry(), app, user.username)
    return _ai_response(db, user, number, "AI_SECOND_LOOK", res)


@router.post("/applications/{number}/draft-note", dependencies=[Depends(ai_rate_limit)])
def application_draft_note(number: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    app = get_application(db, number)
    res = draft_review_note(db, get_ai_service(), get_registry(), app, user.username)
    return _ai_response(db, user, number, "AI_DRAFT_NOTE", res)


@router.post("/applications/{number}/scenarios/{scenario_id}/explain", dependencies=[Depends(ai_rate_limit)])
def explain(number: str, scenario_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    app = get_application(db, number)
    run = latest_run(db, app.id)
    if not run:
        raise HTTPException(409, "Run the workflow first.")
    res = explain_scenario(db, get_ai_service(), app, run, scenario_id, user.username)
    if res is None:
        raise HTTPException(404, "Scenario not found in this run")
    return {**res.data, "provider": res.provider, "model": res.model, "notice": res.notice}


@router.post("/applications/{number}/review")
def human_review(number: str, body: ReviewAction, db: Session = Depends(get_db), user: User = Depends(current_user)):
    app = get_application(db, number)
    run = latest_run(db, app.id)
    previous = app.status
    details: dict = {}
    if body.action in ("approve_simulated", "decline_simulated"):
        try:
            details = governance.decide(db, app, run, user, body.action, body.reason_code, body.comment)
        except governance.GovernanceError as e:
            raise HTTPException(e.status, str(e)) from e
    elif body.action == "request_information":
        if app.status in CLOSED_STATUSES or app.status == "PENDING_SECOND_APPROVAL":
            raise HTTPException(409, "Information cannot be requested while a decision is recorded or pending.")
        d = current_facts(db, app, get_registry())["derived"]
        items = outstanding_items(d)
        draft = MockOutlookAdapter().draft_evidence_request(app.applicant.email or "applicant@example.com",
                                                            app.application_number, items or [body.comment])
        details["draft_message"] = draft_as_dict(draft)
        req = governance.open_evidence_request(db, app, items or [body.comment], user.username)
        details["due_date"] = req.due_date.isoformat()
        app.status = "INFORMATION_REQUESTED"
    elif body.action == "reopen":
        ensure_role(user, "supervisor")
        if app.status not in CLOSED_STATUSES:
            raise HTTPException(409, "Only a decided application can be reopened.")
        app.status = "NEEDS_REEVALUATION"
    db.add(HumanReview(application_id=app.id, run_id=run.id if run else None, action=body.action,
                       reason_code=body.reason_code, comment=body.comment, details=details,
                       reviewer=user.username, reviewer_role=user.role))
    app.updated_at = utcnow()
    audit(db, actor=user.username, role=user.role, action=f"REVIEW_{body.action.upper()}",
          entity_type="application", entity_ref=number, previous={"status": previous}, new={"status": app.status},
          reason=f"{body.reason_code}: {body.comment}",
          rule_config_hash=run.rule_config.content_hash if run else None)
    db.commit()
    return {**details, "status": app.status}


@router.get("/approvals")
def approvals(db: Session = Depends(get_db), status: str = Query("pending", max_length=16)):
    rows = db.scalars(select(ApprovalRequest).options(selectinload(ApprovalRequest.application))
                      .where(ApprovalRequest.status == status).order_by(ApprovalRequest.id.desc()).limit(100)).all()
    return {"items": [ser.approval(r) for r in rows]}


@router.post("/approvals/{approval_id}/decide")
def decide_approval(approval_id: int, body: ApprovalDecision, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    req = db.get(ApprovalRequest, approval_id)
    if not req:
        raise HTTPException(404, "Approval request not found")
    try:
        out = governance.second_decision(db, req, user, body.approve, body.comment)
    except governance.GovernanceError as e:
        raise HTTPException(e.status, str(e)) from e
    db.commit()
    return out


@router.get("/evidence-requests")
def evidence_requests(db: Session = Depends(get_db), status: str = Query("open", max_length=16)):
    rows = db.scalars(select(EvidenceRequest).options(selectinload(EvidenceRequest.application))
                      .where(EvidenceRequest.status == status).order_by(EvidenceRequest.due_date).limit(200)).all()
    return {"items": [ser.evidence(r) for r in rows]}


@router.post("/evidence-requests/{request_id}/close")
def close_evidence_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    req = db.get(EvidenceRequest, request_id)
    if not req or req.status != "open":
        raise HTTPException(404, "Open evidence request not found")
    req.status, req.closed_at = "closed", utcnow()
    audit(db, actor=user.username, role=user.role, action="EVIDENCE_REQUEST_CLOSED", entity_type="application",
          entity_ref=req.application.application_number, previous={"status": "open"}, new={"status": "closed"})
    db.commit()
    return {"ok": True}


@router.get("/reviews/queue")
def review_queue(db: Session = Depends(get_db)):
    apps = db.scalars(select(Application).options(selectinload(Application.applicant))
                      .where(Application.status.in_(OPEN_QUEUE))
                      .order_by(Application.priority != "high", Application.received_at)).all()
    items = []
    for a in apps:
        run = latest_run(db, a.id)
        reasons = [f"{e.scenario_id} {e.outcome}: {e.reason}" for e in run.executions
                   if e.counts_in_run and e.outcome in ("REFER", "FAIL")
                   and e.scenario_id not in ("S15", "S16")] if run else []
        level = governance.requirements_for("approve_simulated", run.final_status)[0] if run else None
        items.append({**_row(a), "reasons": reasons[:4], "authority_level": level})
    return {"total": len(items), "items": items}
