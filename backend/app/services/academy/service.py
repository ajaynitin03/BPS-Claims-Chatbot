"""Learning journey: watch the video, pass the check, practise in the simulator, pass the final, get the certificate.

Nothing here trusts the browser. Watching is counted from the player's heartbeats against the server's own clock, answers
are graded here, and the keyed answers leave the server only after an attempt has been submitted.
"""
from __future__ import annotations

import random
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AcademyAttempt, AcademyCertificate, AcademyProgress, SimSession, User, utcnow
from app.services.academy.content import Course, course
from app.services.audit import audit

SPEED_ALLOWANCE = 1.5   # at most this much video may be credited per second of real time (covers 1.25x playback)
BEAT_WINDOW = 20.0      # a heartbeat further apart than this is treated as the player having been closed
GRACE_SECONDS = 60


def _utc(dt: datetime | None) -> datetime | None:
    """SQLite drops the time zone; everything is stored in UTC."""
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    return _utc(dt).isoformat().replace("+00:00", "Z") if dt else None


# ---- watching -----------------------------------------------------------------------------------------------

def progress_row(db: Session, user: User, c: Course) -> AcademyProgress:
    row = db.scalar(select(AcademyProgress).where(AcademyProgress.username == user.username,
                                                  AcademyProgress.course_id == c.id))
    if row is None:
        row = AcademyProgress(username=user.username, course_id=c.id, verified_seconds=0.0, position=0.0, furthest=0.0,
                              video_done=False)
        db.add(row)
        db.flush()
    return row


def heartbeat(db: Session, user: User, position: float, playing: bool) -> dict:
    c = course()
    duration = float(c.video["duration_seconds"])
    row = progress_row(db, user, c)
    now = utcnow()
    position = max(0.0, min(float(position), duration))
    if playing and row.last_beat_at is not None:
        elapsed = (now - _utc(row.last_beat_at)).total_seconds()
        if 0 < elapsed <= BEAT_WINDOW:
            moved = position - row.position
            credit = min(max(moved, 0.0), elapsed * SPEED_ALLOWANCE + 0.5)  # skipping ahead earns nothing
            row.verified_seconds = min(duration, row.verified_seconds + credit)
            if credit > 0 and moved <= elapsed * SPEED_ALLOWANCE + 0.5:
                row.furthest = max(row.furthest, position)
    row.position = position
    row.last_beat_at = now if playing else None
    row.updated_at = now
    need = duration * c.video["watch_required_percent"] / 100
    if not row.video_done and row.verified_seconds >= need and row.furthest >= duration - 30:
        row.video_done, row.video_done_at = True, now
        audit(db, actor=user.username, role=user.role, action="ACADEMY_VIDEO_COMPLETED", entity_type="academy",
              entity_ref=c.id, new={"verified_seconds": round(row.verified_seconds)})
    db.commit()
    return watch_view(row, c)


def watch_view(row: AcademyProgress | None, c: Course) -> dict:
    duration = float(c.video["duration_seconds"])
    verified = row.verified_seconds if row else 0.0
    return {"position": round(row.position, 1) if row else 0.0, "furthest": round(row.furthest, 1) if row else 0.0,
            "verified_seconds": round(verified, 1), "percent": min(100, round(100 * verified / duration)),
            "required_percent": c.video["watch_required_percent"], "done": bool(row and row.video_done)}


# ---- practice (the simulator) -------------------------------------------------------------------------------

def practice_status(db: Session, username: str, c: Course) -> dict:
    required, recommended = c.data["practice"]["required"], c.data["practice"].get("recommended", [])
    rows = db.scalars(select(SimSession).where(SimSession.username == username, SimSession.status == "finished",
                                               SimSession.mode == "test")).all()
    best: dict[str, int] = {}
    for r in rows:
        if r.passed and r.score is not None:
            best[r.scenario_id] = max(best.get(r.scenario_id, 0), r.score)
    from app.services.simulator import config as simconfig
    known = simconfig.scenarios()
    titles = {sid: s.title for sid, s in known.items()}
    def card(sid: str) -> dict:
        return {"scenario_id": sid, "title": titles.get(sid, sid), "passed": sid in best, "best": best.get(sid)}
    def story_card(sid: str) -> dict:
        story = known[sid].story  # who it is about and the headline; never the care scoring
        return {**card(sid), "who": story["who"], "headline": story["headline"]}
    recommended = [s for s in recommended if s in titles]
    return {"required": [card(s) for s in required], "recommended": [card(s) for s in recommended],
            "stories": [story_card(s) for s in recommended if known[s].story],
            "done": all(s in best for s in required)}


# ---- assessments --------------------------------------------------------------------------------------------

def _attempts(db: Session, username: str, kind: str) -> list[AcademyAttempt]:
    return list(db.scalars(select(AcademyAttempt).where(AcademyAttempt.username == username, AcademyAttempt.kind == kind)
                           .order_by(AcademyAttempt.id)))


def assessment_status(db: Session, user: User, kind: str, c: Course) -> dict:
    rows = _attempts(db, user.username, kind)
    done = [r for r in rows if r.status == "finished"]
    best = max((r.score or 0 for r in done), default=None)
    active = next((r for r in rows if r.status == "active"), None)
    today = utcnow() - timedelta(hours=24)
    return {"attempts": len(done), "best": best, "passed": any(r.passed for r in done),
            "last": done[-1].score if done else None, "active_ref": active.ref if active else None,
            "attempts_left_today": max(0, c.data["final"]["max_attempts_per_day"] - sum(1 for r in done if r.finished_at and _utc(r.finished_at) >= today))
            if kind == "final" else None}


def overview(db: Session, user: User) -> dict:
    c = course()
    watch = watch_view(db.scalar(select(AcademyProgress).where(AcademyProgress.username == user.username,
                                                               AcademyProgress.course_id == c.id)), c)
    check = assessment_status(db, user, "check", c)
    practice = practice_status(db, user.username, c)
    final = assessment_status(db, user, "final", c)
    cert = db.scalar(select(AcademyCertificate).where(AcademyCertificate.username == user.username,
                                                      AcademyCertificate.course_id == c.id))
    unlocked = {"video": True, "check": watch["done"], "practice": watch["done"],
                "final": watch["done"] and check["passed"] and practice["done"], "certificate": cert is not None}
    why = {"check": "Finish the video first.", "practice": "Finish the video first.",
           "final": ("Finish the video first." if not watch["done"] else "Pass the knowledge check first." if not check["passed"]
                     else "Pass the required scenarios in Test mode first." if not practice["done"] else "")}
    steps = [("video", "Watch the video", watch["done"]), ("check", "Knowledge check", check["passed"]),
             ("practice", "Practise in the simulator", practice["done"]), ("final", "Final assessment", final["passed"]),
             ("certificate", "Certificate", cert is not None)]
    current = next((k for k, _, done in steps if not done), "certificate")
    return {"course": c.public(), "watch": watch, "check": check, "practice": practice, "final": final,
            "unlocked": unlocked, "locked_reason": why, "current": current,
            "steps": [{"key": k, "label": t, "done": d} for k, t, d in steps],
            "certificate": certificate_view(cert) if cert else None}


def _pick(c: Course, kind: str, rng: random.Random) -> list[str]:
    bank = list(c.questions.values())
    if kind == "check":
        chosen = [q["id"] for q in bank if q.get("in_video")]
        rest = [q["id"] for q in bank if q["id"] not in chosen]
        rng.shuffle(rest)
        return chosen + rest[: max(0, c.data["check"]["questions_per_attempt"] - len(chosen))]
    need = c.data["final"]["questions_per_attempt"]
    by_stage: dict[str, list[str]] = {}
    for q in bank:
        by_stage.setdefault(q["stage"], []).append(q["id"])
    chosen: list[str] = []
    for ids in by_stage.values():          # every stage of the process is tested at least once
        chosen.append(rng.choice(ids))
    rest = [q["id"] for q in bank if q["id"] not in chosen]
    rng.shuffle(rest)
    chosen += rest[: need - len(chosen)]
    return chosen


def _question_view(c: Course, item: dict) -> dict:
    q = c.questions[item["id"]]
    return {"id": q["id"], "stage": q["stage"], "text": q["q"],
            "options": [{"index": pos, "text": q["options"][orig]} for pos, orig in enumerate(item["order"])]}


def attempt_view(c: Course, a: AcademyAttempt) -> dict:
    out = {"ref": a.ref, "kind": a.kind, "status": a.status, "started_at": _iso(a.started_at),
           "deadline": _iso(a.deadline), "pass_mark": c.pass_mark,
           "questions": [_question_view(c, i) for i in a.plan]}
    # what was chosen is shown as the position on screen, so a refresh keeps the selection
    chosen = {}
    for i in a.plan:
        picked = a.answers.get(i["id"])
        if picked is not None and picked in i["order"]:
            chosen[i["id"]] = i["order"].index(picked)
    out["chosen"] = chosen
    if a.status == "finished":
        out.update(score=a.score, passed=a.passed, result=a.result)
    return out


def start_attempt(db: Session, user: User, kind: str) -> dict:
    c = course()
    state = overview(db, user)
    if not state["unlocked"][kind]:
        raise HTTPException(409, state["locked_reason"][kind] or "This step is not open yet.")
    rows = _attempts(db, user.username, kind)
    active = next((r for r in rows if r.status == "active"), None)
    if active is not None:
        if active.deadline and utcnow() > _utc(active.deadline) + timedelta(seconds=GRACE_SECONDS):
            finish_attempt(db, user, active)           # an abandoned timed attempt is closed, not resumed
        else:
            return attempt_view(c, active)
    if kind == "final" and state["final"]["attempts_left_today"] <= 0:
        raise HTTPException(429, "You have used today's attempts. Revise the video chapters you missed and try again tomorrow.")
    rng = random.Random(secrets.randbits(64))
    plan = []
    for qid in _pick(c, kind, rng):
        order = list(range(len(c.questions[qid]["options"])))
        rng.shuffle(order)
        plan.append({"id": qid, "order": order})
    rng.shuffle(plan)
    a = AcademyAttempt(ref=secrets.token_hex(8), username=user.username, display_name=user.display_name, course_id=c.id,
                       kind=kind, plan=plan, answers={},
                       deadline=utcnow() + timedelta(minutes=c.data["final"]["minutes"]) if kind == "final" else None)
    db.add(a)
    audit(db, actor=user.username, role=user.role, action="ACADEMY_ATTEMPT_STARTED", entity_type="academy",
          entity_ref=a.ref, new={"kind": kind, "questions": len(plan)})
    db.commit()
    return attempt_view(c, a)


def owned(db: Session, ref: str, user: User) -> AcademyAttempt:
    a = db.scalar(select(AcademyAttempt).where(AcademyAttempt.ref == ref, AcademyAttempt.username == user.username))
    if a is None:
        raise HTTPException(404, "Attempt not found.")
    return a


def answer(db: Session, user: User, ref: str, question_id: str, position: int) -> dict:
    a = owned(db, ref, user)
    if a.status != "active":
        raise HTTPException(409, "This attempt is finished.")
    if a.deadline and utcnow() > _utc(a.deadline) + timedelta(seconds=GRACE_SECONDS):
        raise HTTPException(409, "Time is up. Submit to see your result.")
    item = next((i for i in a.plan if i["id"] == question_id), None)
    if item is None or not 0 <= position < len(item["order"]):
        raise HTTPException(422, "That is not an option for this question.")
    a.answers = {**a.answers, question_id: item["order"][position]}   # a new dict, so the change is saved
    db.commit()
    return {"saved": True, "answered": len(a.answers), "total": len(a.plan)}


def finish_attempt(db: Session, user: User, a: AcademyAttempt) -> AcademyAttempt:
    c = course()
    if a.status == "finished":
        return a
    rows, right = [], 0
    for item in a.plan:
        q = c.questions[item["id"]]
        picked = a.answers.get(item["id"])
        correct = picked == q["answer"]
        right += correct
        rows.append({"id": q["id"], "stage": q["stage"], "text": q["q"], "kc_steps": q.get("kc_steps", []),
                     "correct": correct, "answered": picked is not None,
                     "your_answer": q["options"][picked] if picked is not None else None,
                     "right_answer": q["options"][q["answer"]], "why": q["why"]})
    a.score = round(100 * right / len(a.plan))
    a.passed = a.score >= c.pass_mark
    a.status, a.finished_at = "finished", utcnow()
    stages: dict[str, list[int]] = {}
    for r in rows:
        s = stages.setdefault(r["stage"], [0, 0])
        s[0] += r["correct"]
        s[1] += 1
    a.result = {"right": right, "total": len(rows), "questions": rows,
                "stages": [{"stage": k, "right": v[0], "total": v[1]} for k, v in stages.items()]}
    audit(db, actor=a.username, role=user.role, action="ACADEMY_ATTEMPT_FINISHED", entity_type="academy",
          entity_ref=a.ref, new={"kind": a.kind, "score": a.score, "passed": a.passed})
    db.flush()
    if a.kind == "final" and a.passed:
        issue_certificate(db, user)
    db.commit()
    return a


def submit(db: Session, user: User, ref: str) -> dict:
    a = owned(db, ref, user)
    return attempt_view(course(), finish_attempt(db, user, a))


def get_attempt(db: Session, user: User, ref: str) -> dict:
    return attempt_view(course(), owned(db, ref, user))


# ---- certificate --------------------------------------------------------------------------------------------

def certificate_view(cert: AcademyCertificate) -> dict:
    return {"code": cert.code, "name": cert.display_name, "course": cert.course_title, "score": cert.final_score,
            "issued_at": _iso(cert.issued_at)}


def issue_certificate(db: Session, user: User) -> AcademyCertificate | None:
    c = course()
    existing = db.scalar(select(AcademyCertificate).where(AcademyCertificate.username == user.username,
                                                          AcademyCertificate.course_id == c.id))
    if existing:
        return existing
    state = overview(db, user)
    if not (state["watch"]["done"] and state["check"]["passed"] and state["practice"]["done"] and state["final"]["passed"]):
        return None
    cert = AcademyCertificate(code="BPS-" + secrets.token_hex(4).upper(), username=user.username,
                              display_name=user.display_name, course_id=c.id, course_title=c.data["title"],
                              final_score=state["final"]["best"] or 0)
    db.add(cert)
    audit(db, actor=user.username, role=user.role, action="ACADEMY_CERTIFICATE_ISSUED", entity_type="academy",
          entity_ref=cert.code, new={"course": c.id, "score": cert.final_score})
    db.flush()
    return cert


def verify_certificate(db: Session, code: str) -> dict:
    cert = db.scalar(select(AcademyCertificate).where(AcademyCertificate.code == code.strip().upper()))
    if cert is None:
        return {"valid": False}
    return {"valid": True, **certificate_view(cert)}


def reset_user(db: Session, username: str) -> None:
    """Used by the demo reset: forget one person's academy progress."""
    for model in (AcademyProgress, AcademyAttempt, AcademyCertificate):
        for row in db.scalars(select(model).where(model.username == username)):
            db.delete(row)


def total_attempts(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(AcademyAttempt)) or 0
