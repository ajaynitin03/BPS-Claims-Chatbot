"""ORM -> JSON dictionaries."""
from __future__ import annotations

from app.models import AuditLog


def iso(v):  # noqa: ANN001, ANN201
    if v is None:
        return None
    s = v.isoformat()
    # SQLite drops tzinfo; all timestamps are written in UTC
    return s + "Z" if hasattr(v, "hour") and v.tzinfo is None else s


def audit(a: AuditLog) -> dict:
    return {"id": a.id, "actor": a.actor, "role": a.actor_role, "action": a.action, "entity_type": a.entity_type,
            "entity_ref": a.entity_ref, "previous_state": a.previous_state, "new_state": a.new_state,
            "reason": a.reason, "rule_config_hash": a.rule_config_hash, "ai_run_id": a.ai_run_id,
            "correlation_id": a.correlation_id, "created_at": iso(a.created_at), "entry_hash": a.entry_hash}
