"""The processing team's side: the step list, a checklist per case, flags for the underwriter and handover.

The checklist works for any case reference, including cases that only exist in the team's own underwriting system.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import serializers as ser
from app.api.deps import current_user, require_role
from app.db.session import get_db
from app.models import Application, RiskFlag, User, Worksheet, utcnow
from app.schemas.api import FlagCreate, HandoverCreate, StepUpdate, WorksheetCreate
from app.services.ai import safety
from app.services.ai.tasks import latest_run
from app.services.audit import audit
from app.services.chat import steps, worksheets
from app.services.chat.attention import attention
from app.services.rules.registry import get_registry

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])


def _owned(db: Session, worksheet_id: int, user: User) -> Worksheet:
    w = db.get(Worksheet, worksheet_id)
    if w is None or w.owner != user.username:
        raise HTTPException(404, "Checklist not found")
    return w


def _screen(*texts: str) -> None:
    for text in texts:
        blocked = safety.blocked_pii(text)
        if blocked:
            raise HTTPException(400, f"That looks like real sensitive data ({', '.join(blocked)}). Use made-up data only.")


def _worksheet(db: Session, w: Worksheet) -> dict:
    registry = get_registry()
    summary = worksheets.summary(registry, w)
    app = db.scalar(select(Application).where(Application.application_number == w.case_ref))
    run = latest_run(db, app.id) if app else None
    system = {e.sequence: e.outcome for e in run.executions} if run else {}
    items = []
    for item in steps.catalogue(registry, w.product_line):
        mine = w.steps.get(str(item["number"]), {})
        items.append({**item, "state": mine.get("state", ""), "note": mine.get("note", ""),
                      "system": system.get(item["number"])})
    flags = db.scalars(select(RiskFlag).where(RiskFlag.worksheet_id == w.id).order_by(RiskFlag.id)).all()
    return {"id": w.id, "case_ref": w.case_ref, "product_line": w.product_line, "status": w.status,
            "in_this_app": bool(app), "items": items, "flags": [_flag(f) for f in flags], **summary}


def _flag(f: RiskFlag) -> dict:
    return {"id": f.id, "case_ref": f.case_ref, "product_line": f.product_line, "kind": f.kind, "step": f.step,
            "note": f.note, "raised_by": f.raised_by, "raised_at": ser.iso(f.raised_at), "status": f.status,
            "seen_by": f.seen_by, "in_this_app": f.case_ref.startswith("APP-")}


@router.get("/attention")
def today(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"groups": attention(db, get_registry(), user)}


@router.get("/guide/steps")
def guide(product: str | None = Query(None, pattern="^(auto|homeowners|renters|landlord|life)$")):
    return {"steps": steps.catalogue(get_registry(), product)}


@router.get("/worksheets")
def mine(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Worksheet).where(Worksheet.owner == user.username)
                      .order_by(Worksheet.updated_at.desc()).limit(15)).all()
    return {"items": [{"id": w.id, "case_ref": w.case_ref, "product_line": w.product_line, "status": w.status}
                      for w in rows]}


@router.post("/worksheets", status_code=201)
def start(body: WorksheetCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ref = " ".join(body.case_ref.split()).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9 /_.#-]{1,47}", ref):
        raise HTTPException(422, "Use letters, numbers, spaces and - / _ . # only.")
    _screen(ref)
    app = db.scalar(select(Application).where(Application.application_number == ref))
    product = app.product_line if app else body.product_line
    if product is None:
        raise HTTPException(422, "Choose the product for this case.")
    w = db.scalar(select(Worksheet).where(Worksheet.owner == user.username, Worksheet.case_ref == ref))
    if w is None:
        w = Worksheet(owner=user.username, case_ref=ref, product_line=product, steps={})
        db.add(w)
        db.commit()
    return _worksheet(db, w)


@router.get("/worksheets/{worksheet_id}")
def detail(worksheet_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _worksheet(db, _owned(db, worksheet_id, user))


def _set_step(w: Worksheet, number: int, state: str, note: str) -> None:
    updated = dict(w.steps)
    if state or note:
        updated[str(number)] = {"state": state, "note": note}
    else:
        updated.pop(str(number), None)
    w.steps = updated
    w.status = "open"  # any change after handover reopens the checklist
    w.updated_at = utcnow()


def _step_or_404(w: Worksheet, number: int) -> None:
    scenario = next((s for s in get_registry().workflow.scenarios if s.sequence == number), None)
    if scenario is None or not steps.applies(scenario, w.product_line):
        raise HTTPException(404, "That step does not apply to this product.")


@router.patch("/worksheets/{worksheet_id}/steps/{number}")
def mark(worksheet_id: int, number: int, body: StepUpdate, db: Session = Depends(get_db),
         user: User = Depends(current_user)):
    w = _owned(db, worksheet_id, user)
    _step_or_404(w, number)
    if body.state == "fast" and number != 1:
        raise HTTPException(422, "Only step 1 can pass a file on the fast track.")
    _screen(body.note)
    _set_step(w, number, body.state, body.note)
    db.commit()
    return _worksheet(db, w)


@router.post("/worksheets/{worksheet_id}/flag", status_code=201)
def flag(worksheet_id: int, body: FlagCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    w = _owned(db, worksheet_id, user)
    _step_or_404(w, body.step)
    _screen(body.note)
    _set_step(w, body.step, "risk", body.note)
    db.add(RiskFlag(worksheet_id=w.id, case_ref=w.case_ref, product_line=w.product_line, kind="risk", step=body.step,
                    note=body.note, raised_by=user.username))
    audit(db, actor=user.username, role=user.role, action="RISK_FLAGGED", entity_type="worksheet",
          entity_ref=w.case_ref, new={"step": body.step}, reason=body.note)
    db.commit()
    return _worksheet(db, w)


@router.post("/worksheets/{worksheet_id}/send", status_code=201)
def send(worksheet_id: int, body: HandoverCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    w = _owned(db, worksheet_id, user)
    summary = worksheets.summary(get_registry(), w)
    if summary["open"] and not body.confirm_open:
        raise HTTPException(409, f"Steps not checked yet: {', '.join(map(str, summary['open']))}.")
    _screen(body.note)
    note = worksheets.handover_note(get_registry(), w, body.note)
    db.add(RiskFlag(worksheet_id=w.id, case_ref=w.case_ref, product_line=w.product_line, kind="handover", step=None,
                    note=note, raised_by=user.username))
    w.status, w.updated_at = "sent", utcnow()
    audit(db, actor=user.username, role=user.role, action="SENT_TO_UNDERWRITER", entity_type="worksheet",
          entity_ref=w.case_ref, new={"open_steps": summary["open"]})
    db.commit()
    return _worksheet(db, w)


@router.get("/flags", dependencies=[Depends(require_role("underwriter"))])
def flags(db: Session = Depends(get_db), status: str = Query("open", pattern="^(open|seen)$")):
    rows = db.scalars(select(RiskFlag).where(RiskFlag.status == status).order_by(RiskFlag.id.desc()).limit(100)).all()
    return {"items": [_flag(f) for f in rows]}


@router.post("/flags/{flag_id}/seen")
def seen(flag_id: int, db: Session = Depends(get_db), user: User = Depends(require_role("underwriter"))):
    f = db.get(RiskFlag, flag_id)
    if f is None or f.status != "open":
        raise HTTPException(404, "Open item not found")
    f.status, f.seen_by, f.seen_at = "seen", user.username, utcnow()
    audit(db, actor=user.username, role=user.role, action="FLAG_SEEN", entity_type="worksheet", entity_ref=f.case_ref,
          new={"flag": f.id})
    db.commit()
    return _flag(f)
