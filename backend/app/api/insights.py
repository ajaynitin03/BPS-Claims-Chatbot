"""Supervisor Insights API. Themes first; names only on an explicit, audited request."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.session import get_db
from app.models import User
from app.services.audit import audit
from app.services.chat import insights

router = APIRouter(prefix="/api/insights")
Days = Query(30, ge=1, le=365)


@router.get("/summary")
def summary(days: int = Days, db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    return insights.summary(db, days)


@router.get("/themes")
def themes(days: int = Days, db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    return {"themes": insights.themes(db, days)}


@router.get("/queue")
def queue(days: int = Days, db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    return {"items": insights.queue(db, days)}


@router.get("/kcs")
def kcs(days: int = Days, db: Session = Depends(get_db), _: User = Depends(require_role("supervisor"))):
    return {"kcs": insights.kcs_with_questions(db, days)}


@router.get("/heatmap")
def heatmap(kc_id: str = Query(..., max_length=48), days: int = Days, db: Session = Depends(get_db),
            _: User = Depends(require_role("supervisor"))):
    return insights.heatmap(db, kc_id, days)


@router.get("/questions")
def questions(theme: str = Query(..., max_length=240), days: int = Days, reveal: bool = False,
              db: Session = Depends(get_db), user: User = Depends(require_role("supervisor"))):
    """Revealing names is itself written to the audit trail."""
    rows = insights.questions(db, theme, days, reveal)
    if reveal:
        audit(db, actor=user.username, role=user.role, action="INSIGHTS_REVEAL_NAMES", entity_type="insights",
              entity_ref=theme[:48], new={"theme": theme[:200], "days": days, "rows": len(rows)})
        db.commit()
    return {"theme": theme, "revealed": reveal, "items": rows}


@router.get("/export.csv")
def export(days: int = Days, db: Session = Depends(get_db), user: User = Depends(require_role("supervisor"))):
    audit(db, actor=user.username, role=user.role, action="INSIGHTS_EXPORT", entity_type="insights",
          entity_ref="csv", new={"days": days})
    db.commit()
    return Response(insights.export_csv(db, days), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="kc-insights.csv"'})
