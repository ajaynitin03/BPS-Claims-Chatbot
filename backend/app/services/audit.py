"""Append-only, hash-chained audit trail.

Each entry's hash covers its content and the previous entry's hash, so editing or deleting a row is detectable
with `verify_chain`. It is tamper-EVIDENT, not tamper-proof: production needs write-once storage.
"""
from __future__ import annotations

import hashlib
import json
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import AuditLog, utcnow

correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
_FIELDS = ("actor", "actor_role", "action", "entity_type", "entity_ref", "previous_state", "new_state", "reason",
           "rule_config_hash", "ai_run_id", "correlation_id")


def _stamp(dt: datetime) -> str:
    return dt.replace(tzinfo=None).isoformat(timespec="microseconds")  # all timestamps are UTC


def entry_digest(row: AuditLog, prev_hash: str) -> str:
    payload = {f: getattr(row, f) for f in _FIELDS} | {"created_at": _stamp(row.created_at), "prev": prev_hash}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def audit(db: Session, *, actor: str, role: str, action: str, entity_type: str, entity_ref: str,
          previous: dict | None = None, new: dict | None = None, reason: str | None = None,
          rule_config_hash: str | None = None, ai_run_id: int | None = None) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(727272)"))  # serialise chain appends
    row = AuditLog(actor=actor, actor_role=role, action=action, entity_type=entity_type, entity_ref=entity_ref,
                   previous_state=json.loads(json.dumps(previous, default=str)) if previous is not None else None,
                   new_state=json.loads(json.dumps(new, default=str)) if new is not None else None,
                   reason=reason, rule_config_hash=rule_config_hash, ai_run_id=ai_run_id,
                   correlation_id=correlation_id.get(), created_at=utcnow())
    db.add(row)
    db.flush()  # takes the write lock before reading the previous hash
    prev = db.scalar(select(AuditLog.entry_hash).where(AuditLog.id < row.id).order_by(AuditLog.id.desc()).limit(1))
    row.prev_hash = prev or ""
    row.entry_hash = entry_digest(row, row.prev_hash)
    db.flush()


def verify_chain(db: Session) -> dict:
    prev = ""
    count = 0
    for row in db.scalars(select(AuditLog).order_by(AuditLog.id)).yield_per(500):
        count += 1
        if row.prev_hash != prev or row.entry_hash != entry_digest(row, prev):
            return {"intact": False, "entries": count, "first_broken_id": row.id}
        prev = row.entry_hash
    return {"intact": True, "entries": count, "first_broken_id": None, "head": prev}


def archive(db: Session, directory: Path) -> Path | None:
    """Write the whole trail to JSONL before a demo reset, so history is not destroyed."""
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id)).all()
    if not rows:
        return None
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"audit-{utcnow().strftime('%Y%m%dT%H%M%S%f')}.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: getattr(r, k) for k in _FIELDS}
                               | {"id": r.id, "created_at": _stamp(r.created_at), "prev_hash": r.prev_hash,
                                  "entry_hash": r.entry_hash}, default=str, ensure_ascii=False) + "\n")
    return path
