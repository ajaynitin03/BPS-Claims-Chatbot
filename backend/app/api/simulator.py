"""Simulator and KC endpoints.

The KC endpoints (Confluence) are open to every signed-in person. The simulator is for trainees, with supervisors and
administrators allowed in to review. The scenario's answer key never leaves the server.
"""
from __future__ import annotations

import random
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_role
from app.db.session import get_db
from app.models import User
from app.services.audit import audit
from app.services.kc import importer
from app.services.kc import library as kclib
from app.services.simulator import config, drills, insights, service

kc_router = APIRouter(prefix="/api/kc", tags=["kc"], dependencies=[Depends(current_user)])
router = APIRouter(prefix="/api/sim", tags=["simulator"])


def sim_user(user: User = Depends(current_user)) -> User:
    if user.role not in service.SIM_ROLES:
        raise HTTPException(403, "The simulator is for trainees. The assistant is open to everyone.")
    return user


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str = Field(min_length=1, max_length=48)
    mode: str = Field(min_length=1, max_length=12)
    seed: int | None = Field(default=None, ge=0, le=2_000_000_000)  # 0 = the standard data; left out = new data


class KCFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(default="article.kc.yaml", max_length=120)
    content: str = Field(min_length=1, max_length=importer.MAX_BYTES)


class RetryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: str = Field(default="practice", max_length=12)


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usernames: list[str] = Field(min_length=1, max_length=100)
    scenario_id: str = Field(min_length=1, max_length=48)
    mode: str = Field(default="test", max_length=12)
    due_date: date | None = None


class DrillAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=3, max_length=120)
    choice: int = Field(ge=0, le=9)


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_.]+$")
    value: dict | None = None


# ---- KC (Confluence) ---------------------------------------------------------------------------------------

@kc_router.get("/search")
def kc_search(q: str = Query("", max_length=120)):
    return {"query": q, "results": kclib.search(q)}


@kc_router.post("/validate")
def kc_validate(body: KCFile, _: User = Depends(require_role("supervisor"))):
    """Checks an article and reports problems. Saves nothing."""
    return importer.check(body.filename, body.content)


@kc_router.post("/import")
def kc_import(body: KCFile, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    report = importer.save(db, body.filename, body.content)
    if not report["ok"]:
        raise HTTPException(422, {"message": "The article was not saved.", **report})
    audit(db, actor=user.username, role=user.role, action="KC_IMPORTED", entity_type="kc",
          entity_ref=report["info"]["kc_id"], new={"version": report["info"]["version"], "file": report["saved_as"]})
    db.commit()
    return report


@kc_router.post("/convert")
async def kc_convert(file: UploadFile = File(...), _: User = Depends(require_role("supervisor"))):
    """A Word file becomes a Markdown draft to finish and import. Nothing is saved."""
    data = await file.read(5_000_001)
    if len(data) > 5_000_000 or not data.startswith(b"PK") or not (file.filename or "").lower().endswith(".docx"):
        raise HTTPException(422, "Upload a Word file (.docx) under 5 MB.")
    try:
        return {"markdown": importer.docx_to_markdown(data)}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, "That Word file could not be read.") from e


@kc_router.get("/{kc_id}/versions")
def kc_versions(kc_id: str):
    return {"kc_id": kc_id, "versions": importer.versions(kc_id)}


@kc_router.get("/{kc_id}/diff")
def kc_diff(kc_id: str, a: str = Query(max_length=16), b: str = Query(max_length=16)):
    result = importer.diff(kc_id, a, b)
    if result is None:
        raise HTTPException(404, "One of those versions is not available.")
    return result


@kc_router.get("/{kc_id}")
def kc_page(kc_id: str):
    kc = kclib.get(kc_id)
    if kc is None:
        raise HTTPException(404, "KC article not found")
    return kc.public()


# ---- simulator ---------------------------------------------------------------------------------------------

@router.get("/scenarios")
def scenarios(_: User = Depends(sim_user)):
    return {"scenarios": [s.card() for s in config.scenarios().values()], "modes": list(service.MODES)}


@router.post("/sessions")
def start(body: StartIn, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    return service.public_view(service.start(db, user, body.scenario_id, body.mode, body.seed))


@router.get("/sessions")
def sessions(everyone: bool = False, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    return {"sessions": service.listing(db, user, everyone)}


@router.get("/sessions/{ref}")
def session(ref: str, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    return service.public_view(service.owned(db, ref, user))


@router.post("/sessions/{ref}/actions")
def action(ref: str, body: ActionIn, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    row = service.owned(db, ref, user)
    if row.username != user.username:
        raise HTTPException(403, "Only the trainee can act in their own attempt.")
    return service.record(db, row, body.action, body.value)


@router.post("/sessions/{ref}/finish")
def finish(ref: str, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    row = service.owned(db, ref, user)
    if row.username != user.username:
        raise HTTPException(403, "Only the trainee can finish their own attempt.")
    if row.status == "finished":
        return row.result
    result = service.finish(db, row)
    db.commit()
    return result


@router.get("/sessions/{ref}/result")
def result(ref: str, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    row = service.owned(db, ref, user)
    if row.status != "finished":
        raise HTTPException(409, "This attempt is not finished yet.")
    return row.result


@router.post("/sessions/{ref}/retry")
def retry(ref: str, body: RetryIn, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    """Try the same case again, with the same names and numbers. Only after the first attempt is finished."""
    row = service.owned(db, ref, user)
    if row.username != user.username:
        raise HTTPException(403, "Only the trainee can retry their own attempt.")
    if row.status != "finished":
        raise HTTPException(409, "Finish this attempt first.")
    return service.public_view(service.start(db, user, row.scenario_id, body.mode, row.seed))


@router.get("/sessions/{ref}/replay")
def replay(ref: str, user: User = Depends(sim_user), db: Session = Depends(get_db)):
    row = service.owned(db, ref, user)
    if row.status != "finished":
        raise HTTPException(409, "The replay is available once the attempt is finished.")
    return insights.replay(row)


# ---- progress, practice questions, and what supervisors see --------------------------------------------------

@router.get("/progress")
def my_progress(user: User = Depends(sim_user), db: Session = Depends(get_db)):
    return insights.my_progress(db, user)


@router.get("/drills")
def get_drills(count: int = Query(5, ge=1, le=10), user: User = Depends(sim_user), db: Session = Depends(get_db)):
    """Short questions on the steps this person misses most, from the KC. Not scored."""
    kc_ids = sorted({s.kc_id for s in config.scenarios().values()})
    weak = insights.weak_steps(insights._finished(db, {user.username}))  # noqa: SLF001
    rng = random.Random()
    out = []
    for kc_id in kc_ids:
        out += drills.pick(kc_id, weak[:6], count, rng)
    return {"questions": [drills.public(q) for q in out[:count]], "weak_steps": weak[:6]}


@router.post("/drills/answer")
def answer_drill(body: DrillAnswer, _: User = Depends(sim_user)):
    try:
        q = drills.build(body.id)
    except KeyError:
        q = None
    if q is None or body.choice >= len(q["options"]):
        raise HTTPException(404, "Unknown question")
    return {"correct": body.choice == q["answer"], "answer": q["answer"], "explanation": q["explanation"],
            "kc_id": q["kc_id"], "step": q["step"]}


@router.get("/dashboard")
def dashboard(_: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    return insights.dashboard(db)


@router.get("/dashboard.csv")
def dashboard_csv(_: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    return Response(insights.attempts_csv(db), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="kc-trainer-attempts.csv"'})


@router.post("/assignments", status_code=201)
def assign(body: AssignIn, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    return {"assignments": insights.assign(db, user, body.usernames, body.scenario_id, body.mode, body.due_date)}


@router.delete("/assignments/{assignment_id}", status_code=204)
def unassign(assignment_id: int, user: User = Depends(require_role("supervisor")), db: Session = Depends(get_db)):
    insights.remove_assignment(db, user, assignment_id)
