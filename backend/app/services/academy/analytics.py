"""What a supervisor sees: where every learner is in the course, where people struggle, where they stop watching."""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AcademyAttempt, AcademyCertificate, AcademyProgress, SimSession, User, utcnow
from app.services.academy import service
from app.services.academy.content import course

LEARNER_ROLES = ("trainee", "processor", "underwriter")
STATUS = ["Not started", "Watching the video", "Knowledge check", "Practising in the simulator", "Final assessment", "Certified"]


def _csv_safe(value) -> str:  # noqa: ANN001
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _latest(*times: datetime | None) -> datetime | None:
    cleaned = [service._utc(t) for t in times if t]
    return max(cleaned) if cleaned else None


def learners(db: Session) -> list[dict]:
    c = course()
    users = list(db.scalars(select(User).where(User.role.in_(LEARNER_ROLES)).order_by(User.display_name)))
    progress = {p.username: p for p in db.scalars(select(AcademyProgress).where(AcademyProgress.course_id == c.id))}
    attempts: dict[str, list[AcademyAttempt]] = defaultdict(list)
    for a in db.scalars(select(AcademyAttempt).where(AcademyAttempt.course_id == c.id).order_by(AcademyAttempt.id)):
        attempts[a.username].append(a)
    certs = {x.username: x for x in db.scalars(select(AcademyCertificate).where(AcademyCertificate.course_id == c.id))}
    sims: dict[str, list[SimSession]] = defaultdict(list)
    for s in db.scalars(select(SimSession).where(SimSession.status == "finished")):
        sims[s.username].append(s)
    required = c.data["practice"]["required"]
    out = []
    for u in users:
        p = progress.get(u.username)
        mine = attempts.get(u.username, [])
        checks = [a for a in mine if a.kind == "check" and a.status == "finished"]
        finals = [a for a in mine if a.kind == "final" and a.status == "finished"]
        passed_sc = {s.scenario_id for s in sims.get(u.username, []) if s.mode == "test" and s.passed}
        done_required = sum(1 for r in required if r in passed_sc)
        watch = service.watch_view(p, c)
        cert = certs.get(u.username)
        if cert:
            level = 5
        elif not p or (p.verified_seconds < 5 and not p.video_done):
            level = 0
        elif not watch["done"]:
            level = 1
        elif not any(a.passed for a in checks):
            level = 2
        elif done_required < len(required):
            level = 3
        else:
            level = 4
        last = _latest(p.updated_at if p else None, *[a.finished_at or a.started_at for a in mine],
                       *[s.finished_at for s in sims.get(u.username, [])])
        days_idle = (utcnow() - last).days if last and level < 5 else None
        out.append({
            "username": u.username, "name": u.display_name, "role": u.role, "status": STATUS[level], "level": level,
            "video_percent": watch["percent"], "video_done": watch["done"],
            "check_best": max((a.score for a in checks), default=None), "check_attempts": len(checks),
            "practice_done": done_required, "practice_total": len(required),
            "final_best": max((a.score for a in finals), default=None), "final_attempts": len(finals),
            "certified": cert is not None, "last_activity": service._iso(last), "days_idle": days_idle,
            "needs_attention": bool(level < 5 and days_idle is not None and days_idle >= 7)
            or (len(finals) >= 2 and not any(a.passed for a in finals))})
    return out


def team(db: Session) -> dict:
    c = course()
    rows = learners(db)
    n = len(rows)
    funnel = [
        {"label": "Started the video", "count": sum(1 for r in rows if r["level"] >= 1)},
        {"label": "Finished the video", "count": sum(1 for r in rows if r["video_done"])},
        {"label": "Passed the knowledge check", "count": sum(1 for r in rows if r["level"] >= 3)},
        {"label": "Finished required practice", "count": sum(1 for r in rows if r["level"] >= 4)},
        {"label": "Passed the final", "count": sum(1 for r in rows if r["certified"])},
    ]
    q_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    stage_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    finished = list(db.scalars(select(AcademyAttempt).where(AcademyAttempt.course_id == c.id,
                                                            AcademyAttempt.status == "finished")))
    for a in finished:
        for q in (a.result or {}).get("questions", []):
            q_stats[q["id"]][1] += 1
            q_stats[q["id"]][0] += 0 if q["correct"] else 1
            stage_stats[q["stage"]][1] += 1
            stage_stats[q["stage"]][0] += 1 if q["correct"] else 0
    missed = []
    for qid, (wrong, asked) in q_stats.items():
        if asked >= 2 and wrong:
            q = c.questions[qid]
            missed.append({"id": qid, "text": q["q"], "stage": q["stage"], "kc_steps": q.get("kc_steps", []),
                           "asked": asked, "wrong": wrong, "wrong_percent": round(100 * wrong / asked),
                           "right_answer": q["options"][q["answer"]]})
    missed.sort(key=lambda m: (-m["wrong_percent"], -m["asked"]))
    progress = list(db.scalars(select(AcademyProgress).where(AcademyProgress.course_id == c.id)))
    chapters = c.public()["chapters"]
    reached = [{"title": ch["title"], "start": ch["start"],
                "reached": sum(1 for p in progress if p.furthest + 1 >= ch["start"])} for ch in chapters]
    finals = [a for a in finished if a.kind == "final"]
    certs = list(db.scalars(select(AcademyCertificate).where(AcademyCertificate.course_id == c.id)))
    return {"learners": n, "funnel": funnel, "rows": rows,
            "attention": [r for r in rows if r["needs_attention"]],
            "most_missed": missed[:8],
            "stages": [{"stage": k, "right": v[0], "total": v[1], "percent": round(100 * v[0] / v[1])} for k, v in stage_stats.items() if v[1]],
            "chapters_reached": reached,
            "average_final": round(sum(a.score for a in finals) / len(finals)) if finals else None,
            "pass_rate_final": round(100 * sum(1 for a in finals if a.passed) / len(finals)) if finals else None,
            "certificates": len(certs), "pass_mark": c.pass_mark}


def learners_csv(db: Session) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Name", "Username", "Role", "Status", "Video %", "Check best", "Practice done", "Practice required",
                "Final best", "Final attempts", "Certified", "Last activity", "Days idle"])
    for r in learners(db):
        w.writerow([_csv_safe(x) for x in (r["name"], r["username"], r["role"], r["status"], r["video_percent"],
                                           r["check_best"], r["practice_done"], r["practice_total"], r["final_best"],
                                           r["final_attempts"], "Yes" if r["certified"] else "No", r["last_activity"],
                                           r["days_idle"])])
    return buf.getvalue()


def learner_detail(db: Session, username: str) -> dict | None:
    row = next((r for r in learners(db) if r["username"] == username), None)
    if row is None:
        return None
    c = course()
    attempts = list(db.scalars(select(AcademyAttempt).where(AcademyAttempt.username == username,
                                                            AcademyAttempt.status == "finished").order_by(AcademyAttempt.id.desc())))
    wrong: dict[str, int] = defaultdict(int)
    for a in attempts:
        for q in (a.result or {}).get("questions", []):
            if not q["correct"]:
                wrong[q["id"]] += 1
    return {**row, "attempts": [{"ref": a.ref, "kind": a.kind, "score": a.score, "passed": a.passed,
                                 "finished_at": service._iso(a.finished_at)} for a in attempts],
            "weak_questions": [{"id": qid, "text": c.questions[qid]["q"], "kc_steps": c.questions[qid].get("kc_steps", []),
                                "times_wrong": n} for qid, n in sorted(wrong.items(), key=lambda kv: -kv[1])[:6]]}
