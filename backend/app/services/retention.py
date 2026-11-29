"""Retention purge for the most sensitive operational data. Audit entries are never purged here."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.models import AICache, AIRun, APIUsageLog, utcnow
from app.services.governance import get_governance


def purge(db: Session) -> dict:
    r = get_governance().retention
    raw_cutoff = utcnow() - timedelta(days=r.ai_raw_output_days)
    raw = db.execute(update(AIRun).where(AIRun.created_at < raw_cutoff, AIRun.raw_output_redacted.is_not(None))
                     .values(raw_output_redacted=None)).rowcount
    cache = db.execute(delete(AICache).where(AICache.created_at < raw_cutoff)).rowcount
    usage = db.execute(delete(APIUsageLog).where(
        APIUsageLog.created_at < utcnow() - timedelta(days=r.api_usage_log_days))).rowcount
    db.commit()
    return {"ai_raw_outputs_cleared": raw, "cache_entries_deleted": cache, "usage_logs_deleted": usage}
