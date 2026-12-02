"""Database side of the simulator: starting, recording and finishing an attempt."""
from __future__ import annotations

import secrets
import uuid
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SimEvent, SimSession, User, utcnow
from app.services.audit import audit
from app.services.kc import library as kclib
from app.services.simulator import config, engine

MODES = ("guided", "practice", "test")
SIM_ROLES = {"trainee", "supervisor", "admin"}  # who may run the simulator; the assistant is open to everyone
REVIEW_ROLES = {"supervisor", "admin"}  # who may see other people's attempts
TEST_LOCK_HOURS = 3  # an abandoned test stops locking the assistant after this long


def scenario_or_404(scenario_id: str) -> config.Scenario:
    sc = config.scenarios().get(scenario_id)
    if sc is None:
        raise HTTPException(404, "Unknown scenario")
    return sc


def scenario_of(row: SimSession) -> config.Scenario:
    """The case this attempt is running: the scenario, with the names and numbers drawn for this attempt."""
    sc = config.scenario_for(row.scenario_id, row.seed)
    if sc is None:
        raise HTTPException(404, "Unknown scenario")
    return sc


def start(db: Session, user: User, scenario_id: str, mode: str, seed: int | None = None) -> SimSession:
    """seed=None draws new data for the attempt. seed=0 is the standard data written in the answer key."""
    if mode not in MODES:
        raise HTTPException(422, f"mode must be one of {', '.join(MODES)}")
    sc = scenario_or_404(scenario_id)
    kc = kclib.get(sc.kc_id)
    row = SimSession(ref=uuid.uuid4().hex[:16], username=user.username, display_name=user.display_name,
                     scenario_id=sc.id, kc_id=sc.kc_id, mode=mode,
                     seed=secrets.randbelow(2_000_000_000) + 1 if seed is None else seed,
                     kc_version=kc.version if kc else "")
    db.add(row)
    db.flush()
    audit(db, actor=user.username, role=user.role, action="SIM_STARTED", entity_type="sim_session",
          entity_ref=row.ref, new={"scenario": sc.id, "mode": mode})
    db.commit()
    return row


def active_test(db: Session, username: str) -> SimSession | None:
    """The unfinished Test-mode attempt that keeps this person out of the assistant, if there is one."""
    since = utcnow() - timedelta(hours=TEST_LOCK_HOURS)
    return db.scalar(select(SimSession).where(
        SimSession.username == username, SimSession.mode == "test", SimSession.status == "active",
        SimSession.started_at > since).order_by(SimSession.id.desc()))


def owned(db: Session, ref: str, user: User) -> SimSession:
    row = db.scalar(select(SimSession).where(SimSession.ref == ref))
    if row is None or (row.username != user.username and user.role not in REVIEW_ROLES):
        raise HTTPException(404, "Attempt not found")
    return row


def _state(row: SimSession, scenario: config.Scenario) -> engine.State:
    return engine.replay(scenario, [(e.action, e.value) for e in row.events])


def _kc_refs(item: config.Item, kc) -> list[dict]:  # noqa: ANN001
    return [{"step": n, "text": kc.step_text(n) if kc else ""} for n in item.kc]


def _progress(scenario: config.Scenario, state: engine.State) -> dict:
    return {"done": len(state.resolved), "total": len(scenario.items)}


def public_view(row: SimSession) -> dict:
    sc = scenario_of(row)
    kc = kclib.get(sc.kc_id)
    state = _state(row, sc)
    view = {"ref": row.ref, "mode": row.mode, "status": row.status, "scenario": sc.card(), "public": sc.public,
            "started_at": row.started_at.isoformat(), "kc_title": kc.title if kc else "",
            "assistant_allowed": row.mode != "test"}
    if sc.story:
        view["story"] = sc.story_public()
        view["pending_moment"] = engine.pending_moment(sc, state)
    if row.mode == "guided" and kc:
        view["callouts"] = {s["id"]: s["callouts"] for s in kc.screens if s["callouts"]}
    if row.mode != "test":
        view["progress"] = _progress(sc, state)
    return view


def record(db: Session, row: SimSession, action: str, value: dict | None) -> dict:
    if row.status != "active":
        raise HTTPException(409, "This attempt is already finished.")
    sc = scenario_of(row)
    kc = kclib.get(sc.kc_id)
    state = _state(row, sc)
    if action == engine.MOMENT_ACTION:
        problem = engine.moment_error(sc, state, value)
        if problem:
            raise HTTPException(422, problem)
    out = engine.apply_action(sc, state, action, value)
    db.add(SimEvent(session_id=row.id, seq=len(row.events) + 1, action=action, value=value, kind=out.kind,
                    item_id=out.item.id if out.item else None, credit=out.credit if out.kind != "info" else None))
    db.flush()
    db.refresh(row)
    reply: dict = {"recorded": True, "effect": out.effect, "completed": False}
    if sc.story:
        reply["pending_moment"] = None if state.done else engine.pending_moment(sc, state)
        if action == engine.MOMENT_ACTION and row.mode != "test":  # a test shows the reasons only at the end
            reply["moment_feedback"] = engine.moment_feedback(sc, value["moment"], value["choice"])
    if row.mode != "test":
        reply["progress"] = _progress(sc, state)
        reply["feedback"] = _feedback(row.mode, out, kc)
        if row.mode == "guided" and out.next_item:
            reply["next"] = {"label": out.next_item.label, "kc": _kc_refs(out.next_item, kc)}
    if state.done:
        reply["completed"] = True
        reply["result"] = finish(db, row)
    db.commit()
    return reply


def _feedback(mode: str, out: engine.Outcome, kc) -> dict | None:  # noqa: ANN001
    if out.kind == "info":
        return None
    item = out.item
    if out.kind == "unexpected":
        if mode == "guided" and out.next_item:
            return {"level": "warn", "message": f"That is not part of this process right now. Next: {out.next_item.label}.",
                    "kc": _kc_refs(out.next_item, kc)}
        return {"level": "warn", "message": "That action is not part of the process at this point. Check the KC."}
    ok = out.status == "correct"
    if out.kind == "retry":
        return {"level": "ok" if ok else "warn",
                "message": "That is right. It was already marked earlier, so it does not change your score."
                if ok else "That still does not match the KC."}
    if ok:
        return {"level": "ok", "message": "Correct."}
    steps = ", ".join(str(n) for n in item.kc)
    if mode == "guided":
        expected = {k: engine.describe(v) for k, v in item.expect.items()}
        return {"level": "warn", "message": f"Not quite. {item.label}.", "expected": expected,
                "kc": _kc_refs(item, kc)}
    return {"level": "warn", "message": f"Not quite. Re-read KC step {steps}."}


def finish(db: Session, row: SimSession) -> dict:
    sc = scenario_of(row)
    kc = kclib.get(sc.kc_id)
    state = _state(row, sc)
    result = engine.grade(sc, state, kc)
    now = utcnow()
    started = row.started_at if row.started_at.tzinfo else row.started_at.replace(tzinfo=now.tzinfo)
    result["duration_seconds"] = int((now - started).total_seconds())
    result["mode"] = row.mode
    result["scenario"] = sc.card()
    result["assumptions"] = list(sc.assumptions)
    result["kc_version"] = row.kc_version
    result["target_minutes"] = sc.target_minutes
    result["seed_retry"] = True  # the same case can be tried again from the result page
    row.status, row.finished_at = "finished", now
    row.score, row.passed, row.result = result["score"], result["passed"], result
    audit(db, actor=row.username, role="trainee", action="SIM_FINISHED", entity_type="sim_session",
          entity_ref=row.ref, new={"scenario": sc.id, "mode": row.mode, "score": row.score, "passed": row.passed})
    return result


def summary(row: SimSession) -> dict:
    sc = config.scenarios().get(row.scenario_id)
    return {"ref": row.ref, "username": row.username, "display_name": row.display_name, "scenario_id": row.scenario_id,
            "scenario_title": sc.title if sc else row.scenario_id, "mode": row.mode, "status": row.status,
            "score": row.score, "passed": row.passed, "started_at": row.started_at.isoformat(),
            "finished_at": row.finished_at.isoformat() if row.finished_at else None}


def listing(db: Session, user: User, everyone: bool) -> list[dict]:
    q = select(SimSession).order_by(SimSession.id.desc()).limit(200)
    if not (everyone and user.role in REVIEW_ROLES):
        q = q.where(SimSession.username == user.username)
    return [summary(r) for r in db.scalars(q)]
