"""What supervisors and trainees can learn from finished attempts: progress, weak spots, pace, replays."""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SimAssignment, SimSession, User, utcnow
from app.services.audit import audit
from app.services.kc import library as kclib
from app.services.simulator import config, engine, service

STAGES = ("guided", "practice", "test")
BAD = {"incorrect", "partial", "skipped", "missed"}


def _finished(db: Session, usernames: set[str] | None = None) -> list[SimSession]:
    q = select(SimSession).where(SimSession.status == "finished")
    if usernames is not None:
        q = q.where(SimSession.username.in_(usernames))
    return list(db.scalars(q.order_by(SimSession.id)))


def _trainees(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == "trainee").order_by(User.display_name)))


# ---- one trainee's path ------------------------------------------------------------------------------------

def progress_for(rows: list[SimSession]) -> dict:
    """Guided -> Practice -> Test for every scenario. Ready means every scenario was passed in Test mode."""
    scenarios = config.scenarios()
    per: dict[str, dict] = {sid: {m: {"attempts": 0, "best": None, "passed": False} for m in STAGES} for sid in scenarios}
    for r in rows:
        cell = per.get(r.scenario_id, {}).get(r.mode)
        if cell is None:
            continue
        cell["attempts"] += 1
        cell["best"] = r.score if cell["best"] is None else max(cell["best"], r.score or 0)
        cell["passed"] = cell["passed"] or bool(r.passed)
    out = []
    for sid, sc in scenarios.items():
        stages = per[sid]
        nxt = next((m for m in STAGES if not stages[m]["passed"]), None)
        out.append({"scenario_id": sid, "title": sc.title, "difficulty": sc.difficulty, "stages": stages, "next": nxt,
                    "done": nxt is None})
    done = sum(1 for p in out if p["done"])
    return {"scenarios": out, "done": done, "total": len(out), "ready": done == len(out)}


def weak_steps(rows: list[SimSession]) -> list[int]:
    """KC step numbers this person got wrong most often, worst first."""
    counts: dict[int, int] = defaultdict(int)
    for r in rows:
        for item in (r.result or {}).get("items", []):
            if item["status"] in BAD and item["status"] != "missed":  # not reaching a step says little about it
                for k in item["kc"]:
                    counts[k["step"]] += 1
    return [n for n, _ in sorted(counts.items(), key=lambda kv: -kv[1])]


def my_progress(db: Session, user: User) -> dict:
    rows = _finished(db, {user.username})
    return {**progress_for(rows), "weak_steps": weak_steps(rows)[:6], "assignments": open_assignments(db, user.username)}


# ---- assignments -------------------------------------------------------------------------------------------

def _done(a: SimAssignment, rows: list[SimSession]) -> bool:
    return any(r.username == a.username and r.scenario_id == a.scenario_id and r.mode == a.mode
               and r.finished_at and r.finished_at >= a.created_at for r in rows)


def _assignment(a: SimAssignment, done: bool) -> dict:
    sc = config.scenarios().get(a.scenario_id)
    return {"id": a.id, "username": a.username, "scenario_id": a.scenario_id, "title": sc.title if sc else a.scenario_id,
            "mode": a.mode, "due_date": a.due_date.isoformat() if a.due_date else None, "assigned_by": a.assigned_by,
            "created_at": a.created_at.isoformat(), "done": done,
            "overdue": bool(not done and a.due_date and a.due_date < date.today())}


def open_assignments(db: Session, username: str) -> list[dict]:
    rows = _finished(db, {username})
    found = db.scalars(select(SimAssignment).where(SimAssignment.username == username).order_by(SimAssignment.id.desc()))
    return [_assignment(a, _done(a, rows)) for a in found]


def assign(db: Session, by: User, usernames: list[str], scenario_id: str, mode: str, due: date | None) -> list[dict]:
    if scenario_id not in config.scenarios():
        raise HTTPException(404, "Unknown scenario")
    if mode not in service.MODES:
        raise HTTPException(422, f"mode must be one of {', '.join(service.MODES)}")
    known = {u.username for u in _trainees(db)}
    missing = [u for u in usernames if u not in known]
    if missing:
        raise HTTPException(404, f"Not a trainee: {', '.join(missing)}")
    made = []
    for name in dict.fromkeys(usernames):
        a = SimAssignment(username=name, scenario_id=scenario_id, mode=mode, due_date=due, assigned_by=by.username)
        db.add(a)
        db.flush()
        audit(db, actor=by.username, role=by.role, action="SIM_ASSIGNED", entity_type="sim_assignment",
              entity_ref=str(a.id), new={"to": name, "scenario": scenario_id, "mode": mode})
        made.append(_assignment(a, False))
    db.commit()
    return made


def all_assignments(db: Session) -> list[dict]:
    rows = _finished(db)
    found = db.scalars(select(SimAssignment).order_by(SimAssignment.id.desc()).limit(300))
    return [_assignment(a, _done(a, rows)) for a in found]


def remove_assignment(db: Session, by: User, assignment_id: int) -> None:
    a = db.get(SimAssignment, assignment_id)
    if a is None:
        raise HTTPException(404, "Assignment not found")
    audit(db, actor=by.username, role=by.role, action="SIM_ASSIGNMENT_REMOVED", entity_type="sim_assignment",
          entity_ref=str(a.id), previous={"to": a.username, "scenario": a.scenario_id})
    db.delete(a)
    db.commit()


# ---- supervisor dashboard ----------------------------------------------------------------------------------

def dashboard(db: Session) -> dict:
    trainees = _trainees(db)
    names = {u.username for u in trainees}
    rows = _finished(db, names)
    scenarios = config.scenarios()

    by_scn: dict[str, list[SimSession]] = defaultdict(list)
    for r in rows:
        by_scn[r.scenario_id].append(r)
    scenario_rows = []
    for sid, sc in scenarios.items():
        rs = by_scn.get(sid, [])
        minutes = [((r.result or {}).get("duration_seconds") or 0) / 60 for r in rs]
        scenario_rows.append({
            "scenario_id": sid, "title": sc.title, "difficulty": sc.difficulty, "target_minutes": sc.target_minutes,
            "attempts": len(rs), "passed": sum(1 for r in rs if r.passed),
            "pass_rate": round(100 * sum(1 for r in rs if r.passed) / len(rs)) if rs else None,
            "avg_score": round(sum(r.score or 0 for r in rs) / len(rs)) if rs else None,
            "avg_minutes": round(sum(minutes) / len(minutes), 1) if rs else None})

    seen: dict[tuple[str, int], dict] = {}
    for r in rows:
        for item in (r.result or {}).get("items", []):
            if item["status"] == "missed":
                continue
            for k in item["kc"]:
                cell = seen.setdefault((r.kc_id, k["step"]), {"kc_id": r.kc_id, "step": k["step"], "text": k["text"][:160],
                                                              "label": item["label"], "seen": 0, "missed": 0})
                cell["seen"] += 1
                cell["missed"] += item["status"] in BAD
    missed = sorted((c for c in seen.values() if c["missed"]), key=lambda c: (-c["missed"], -c["missed"] / c["seen"]))[:10]
    for c in missed:
        c["miss_rate"] = round(100 * c["missed"] / c["seen"])

    trainee_rows = []
    for u in trainees:
        mine = [r for r in rows if r.username == u.username]
        prog = progress_for(mine)
        trainee_rows.append({
            "username": u.username, "display_name": u.display_name, "attempts": len(mine),
            "passed": sum(1 for r in mine if r.passed),
            "avg_score": round(sum(r.score or 0 for r in mine) / len(mine)) if mine else None,
            "last_active": max((r.finished_at for r in mine if r.finished_at), default=None),
            "scenarios_done": prog["done"], "scenarios_total": prog["total"], "ready": prog["ready"],
            "weak_steps": weak_steps(mine)[:3]})
    for t in trainee_rows:
        t["last_active"] = t["last_active"].isoformat() if t["last_active"] else None

    return {"generated_at": utcnow().isoformat(),
            "totals": {"attempts": len(rows), "trainees": len(trainees),
                       "pass_rate": round(100 * sum(1 for r in rows if r.passed) / len(rows)) if rows else None,
                       "ready": sum(1 for t in trainee_rows if t["ready"])},
            "scenarios": scenario_rows, "missed_steps": missed, "trainees": trainee_rows,
            "assignments": all_assignments(db)}


def _csv_safe(value) -> str:  # noqa: ANN001
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text  # stops spreadsheet formula injection


def attempts_csv(db: Session) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["trainee", "name", "scenario", "mode", "score", "passed", "minutes", "wrong_actions", "kc_version",
                "started", "finished"])
    for r in _finished(db, {u.username for u in _trainees(db)}):
        res = r.result or {}
        w.writerow([_csv_safe(v) for v in (
            r.username, r.display_name, r.scenario_id, r.mode, r.score, "yes" if r.passed else "no",
            round((res.get("duration_seconds") or 0) / 60, 1), res.get("wrong_actions"), r.kc_version,
            r.started_at.isoformat(), r.finished_at.isoformat() if r.finished_at else "")])
    return out.getvalue()


# ---- replay of one attempt ---------------------------------------------------------------------------------

def replay(row: SimSession) -> dict:
    """What the trainee did, step by step, next to what the KC expects. Only for finished attempts."""
    sc = service.scenario_of(row)
    kc = kclib.get(sc.kc_id)
    items = {i.id: i for i in sc.items}
    timeline = []
    first = row.events[0].at if row.events else None
    for e in row.events:
        item = items.get(e.item_id) if e.item_id else None
        status = "info" if e.kind == "info" else "outside" if e.kind == "unexpected" else \
            engine.status_for(e.credit or 0.0)
        timeline.append({
            "seq": e.seq, "action": e.action, "label": item.label if item else
            ("Answered a moment in the story" if e.action == engine.MOMENT_ACTION else
             "Looked at the KC or moved around" if e.kind == "info" else "Not part of the process at this point"),
            "status": status, "repeat": e.kind == "retry", "entered": e.value or {},
            "expected": {k: engine.describe(v) for k, v in item.expect.items()} if item else {},
            "kc": [{"step": n, "text": kc.step_text(n) if kc else ""} for n in item.kc] if item else [],
            "seconds": int((e.at - first).total_seconds()) if first and e.at else 0})
    return {"ref": row.ref, "scenario": sc.card(), "mode": row.mode, "timeline": timeline,
            "missed": [r for r in (row.result or {}).get("items", []) if r["status"] in BAD]}
