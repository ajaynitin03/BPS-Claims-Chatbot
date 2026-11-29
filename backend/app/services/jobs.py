"""Small durable job queue on the application database (no Redis/Celery).

Jobs survive restarts: anything left 'running' is re-queued at startup. On PostgreSQL, jobs are claimed with
SELECT ... FOR UPDATE SKIP LOCKED so several workers can share the table.
"""
from __future__ import annotations

import logging
import threading

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.db.session import SessionLocal
from app.models import Application, Job, utcnow
from app.services.audit import audit
from app.services.rules.registry import get_registry
from app.services.underwriting.service import execute

log = logging.getLogger("copilot")
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None
_run_lock = threading.Lock()  # held while a job executes, so a demo reset can wait for it


def enqueue(db: Session, job_type: str, requested_by: str, role: str, payload: dict | None = None) -> Job:
    existing = db.scalar(select(Job).where(Job.job_type == job_type, Job.status.in_(("queued", "running"))))
    if existing:
        return existing
    job = Job(job_type=job_type, requested_by=requested_by, requested_role=role, payload=payload or {})
    db.add(job)
    db.commit()
    _wake.set()
    return job


def _claim(db: Session) -> Job | None:
    q = select(Job).where(Job.status == "queued").order_by(Job.id).limit(1)
    if db.get_bind().dialect.name == "postgresql":
        q = q.with_for_update(skip_locked=True)
    job = db.scalar(q)
    if job:
        job.status = "running"
        db.commit()
    return job


def _batch_evaluate(db: Session, job: Job) -> dict:
    ids = db.scalars(select(Application.id).where(Application.status.in_(("NEW", "NEEDS_REEVALUATION")),
                                                  ~Application.application_number.like("APP-DEMO%"))
                     .order_by(Application.id)).all()
    job.total, job.progress = len(ids), 0
    db.commit()
    outcomes: dict[str, int] = {}
    failed = []
    for app_id in ids:
        app = db.scalar(select(Application).options(selectinload(Application.applicant))
                        .where(Application.id == app_id))
        try:
            run = execute(db, app, get_registry(), job.requested_by, job.requested_role)
            outcomes[run.final_status] = outcomes.get(run.final_status, 0) + 1
            job.progress += 1
            db.commit()
        except Exception as e:  # one bad file must not stop the batch
            db.rollback()
            job = db.get(Job, job.id)
            job.progress += 1
            db.commit()
            failed.append(f"{app_id}: {type(e).__name__}")
    return {"processed": len(ids), "outcomes": outcomes, "failed": failed}


HANDLERS = {"batch_evaluate": _batch_evaluate}


def run_pending() -> int:
    """Process queued jobs now (used by the worker thread and by tests)."""
    done = 0
    while True:
        with _run_lock, SessionLocal() as db:
            job = _claim(db)
            if not job:
                return done
            job_id = job.id
            try:
                result = HANDLERS[job.job_type](db, job)
                job = db.get(Job, job_id)
                job.status, job.result, job.finished_at = "succeeded", result, utcnow()
                audit(db, actor=job.requested_by, role=job.requested_role, action="JOB_COMPLETED",
                      entity_type="job", entity_ref=str(job_id), new={"type": job.job_type, **result})
            except Exception as e:
                db.rollback()
                log.exception("job %s failed", job_id)
                job = db.get(Job, job_id)
                job.status, job.error, job.finished_at = "failed", type(e).__name__, utcnow()
            db.commit()
            done += 1


def pause():  # noqa: ANN201
    return _run_lock


def start_worker() -> None:
    global _thread
    with SessionLocal() as db:
        db.execute(update(Job).where(Job.status == "running").values(status="queued"))
        db.commit()
    _stop.clear()

    def loop() -> None:
        while not _stop.is_set():
            _wake.wait(timeout=5)
            _wake.clear()
            if _stop.is_set():
                break
            try:
                run_pending()
            except Exception:
                log.exception("job worker error")

    _thread = threading.Thread(target=loop, name="job-worker", daemon=True)
    _thread.start()
    _wake.set()


def stop_worker() -> None:
    _stop.set()
    _wake.set()
    if _thread:
        _thread.join(timeout=10)
