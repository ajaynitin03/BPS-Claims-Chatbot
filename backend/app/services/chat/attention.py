"""What needs attention today, for the person asking. Read-only and calculated from the records, not by AI.

This is the one place that would change to read from a real underwriting system: it returns plain groups of
items, whatever they were gathered from.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Application, ApprovalRequest, EvidenceRequest, RiskFlag, User, Worksheet
from app.services.chat import worksheets
from app.services.governance import CLOSED_STATUSES
from app.services.rules.registry import Registry

SOON_DAYS = 3
SHOWN = 8


def _group(key: str, title: str, tone: str, lines: list[str], question: str, count: int | None = None) -> dict:
    return {"key": key, "title": title, "tone": tone, "count": len(lines) if count is None else count,
            "lines": lines[:SHOWN], "question": question}


def attention(db: Session, registry: Registry, user: User, today: date | None = None) -> list[dict]:
    today = today or date.today()
    underwriter = user.role != "processor"

    requests = db.scalars(select(EvidenceRequest).where(EvidenceRequest.status == "open")
                          .order_by(EvidenceRequest.due_date)).all()
    overdue = [f"{r.application.application_number}: information overdue since {r.due_date.isoformat()}"
               for r in requests if r.due_date < today]
    soon = [f"{r.application.application_number}: information due {r.due_date.isoformat()}"
            for r in requests if today <= r.due_date <= today + timedelta(days=SOON_DAYS)]

    urgent = db.scalars(select(Application).where(
        Application.priority == "high",
        Application.status.not_in(CLOSED_STATUSES | {"SIMULATED_FAST_TRACK_PASS"}))
        .order_by(Application.received_at)).all()
    high = [f"{a.application_number}: {a.product_line}, {a.status.replace('_', ' ').lower()}" for a in urgent]

    groups: list[dict] = []
    if underwriter:
        flags = db.scalars(select(RiskFlag).where(RiskFlag.status == "open").order_by(RiskFlag.id.desc())).all()
        sent = [f"{f.case_ref}: " + (f"risk at step {f.step}, {f.note}" if f.kind == "risk" else "handed over")
                + f" (from {f.raised_by})" for f in flags]
        approvals = db.scalars(select(ApprovalRequest).where(ApprovalRequest.status == "pending")).all()
        waiting = [f"{a.application.application_number}: {a.action.replace('_', ' ')}, proposed by {a.proposed_by}"
                   for a in approvals]
        groups.append(_group("flags", "Sent by the processing team", "review", sent,
                             "What has the processing team sent me that needs attention today?"))
        groups.append(_group("approvals", "Waiting for a second approval", "ready", waiting,
                             "What is waiting for a second approval today?"))
    else:
        sheets = db.scalars(select(Worksheet).where(Worksheet.owner == user.username, Worksheet.status == "open")
                            .order_by(Worksheet.updated_at.desc())).all()
        unfinished = []
        for w in sheets:
            s = worksheets.summary(registry, w)
            where = f"next is step {s['next']}" if s["next"] else "all checked, not yet sent"
            doubts = f", doubt at step {', '.join(map(str, s['doubts']))}" if s["doubts"] else ""
            unfinished.append(f"{w.case_ref}: {s['done']} of {s['total']} steps checked, {where}{doubts}")
        groups.append(_group("unfinished", "Your unfinished checklists", "ready", unfinished,
                             "What did I leave unfinished, and what should I do first today?"))
    groups.append(_group("overdue", "Information overdue", "decline", overdue,
                         "Which information requests are overdue today?"))
    groups.append(_group("soon", f"Due in {SOON_DAYS} days", "evidence", soon,
                         "Which information requests are due soon, from today?"))
    groups.append(_group("high", "High priority files", "pass", high,
                         "Which high priority files need attention today?"))
    if not underwriter:
        new = db.scalar(select(func.count(Application.id)).where(Application.status == "NEW"))
        groups.append(_group("new", "Not yet checked", "idle",
                             [f"{new} applications in this app have not been checked"] if new else [],
                             "How many applications are still waiting to be checked today?", count=new))
    return groups


def as_lines(groups: list[dict]) -> list[str]:
    lines: list[str] = []
    for g in groups:
        lines.append(f"{g['title']}: {g['count']}")
        lines += [f"  {x}" for x in g["lines"][:5]]
    return lines
