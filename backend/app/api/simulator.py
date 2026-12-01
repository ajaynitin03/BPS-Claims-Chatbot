"""Simulator and KC endpoints.

The KC endpoints (Confluence) are open to every signed-in person. The simulator is for trainees, with supervisors and
administrators allowed in to review. The scenario's answer key never leaves the server.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import User
from app.services.kc import library as kclib
from app.services.simulator import config, service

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


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_.]+$")
    value: dict | None = None


# ---- KC (Confluence) ---------------------------------------------------------------------------------------

@kc_router.get("/search")
def kc_search(q: str = Query("", max_length=120)):
    return {"query": q, "results": kclib.search(q)}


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
    return service.public_view(service.start(db, user, body.scenario_id, body.mode))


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
