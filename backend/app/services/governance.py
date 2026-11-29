"""Authority levels, two-person approval and evidence follow-up. All values come from governance.yaml."""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Application, ApprovalRequest, EvidenceRequest, HumanReview, UnderwritingDecision, User, WorkflowRun, utcnow,
)
from app.services.audit import audit
from app.services.rules.config_schema import load_yaml

CLOSED_STATUSES = {"HUMAN_APPROVED_SIMULATED", "HUMAN_DECLINED_SIMULATED"}
FINAL_BY_ACTION = {"approve_simulated": "HUMAN_APPROVED_SIMULATED", "decline_simulated": "HUMAN_DECLINED_SIMULATED"}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Authority(_Strict):
    approve: dict[str, int]


class FourEyes(_Strict):
    approve_results: list[str]
    always_for_decline: bool
    proposer_level: int
    approver_level: int


class Evidence(_Strict):
    due_days: int
    reminder_days: int


class Retention(_Strict):
    ai_raw_output_days: int
    api_usage_log_days: int


class Governance(_Strict):
    version: str
    synthetic: bool
    authority: Authority
    four_eyes: FourEyes
    evidence: Evidence
    retention: Retention


class GovernanceError(ValueError):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


@lru_cache
def get_governance() -> Governance:
    return Governance.model_validate(load_yaml(get_settings().configuration_dir / "governance.yaml"))


def requirements_for(action: str, run_result: str) -> tuple[int, bool]:
    """(minimum authority level for the actor, needs a second person)."""
    g = get_governance()
    fe = g.four_eyes
    if action == "decline_simulated":
        return fe.proposer_level, fe.always_for_decline
    if run_result in fe.approve_results:
        return fe.proposer_level, True
    return g.authority.approve.get(run_result, fe.approver_level), False


def _apply(db: Session, app: Application, run: WorkflowRun, action: str, rationale: str, decided_by: str) -> None:
    app.status = FINAL_BY_ACTION[action]
    app.updated_at = utcnow()
    db.add(UnderwritingDecision(application_id=app.id, run_id=run.id, decision_source="human", decision=app.status,
                                rationale=rationale, decided_by=decided_by))
    close_evidence(db, app, "closed")


def pending_request(db: Session, application_id: int) -> ApprovalRequest | None:
    return db.scalar(select(ApprovalRequest).where(ApprovalRequest.application_id == application_id,
                                                   ApprovalRequest.status == "pending"))


def decide(db: Session, app: Application, run: WorkflowRun | None, user: User, action: str, reason_code: str,
           comment: str) -> dict:
    """Record a decision, or open a two-person approval request when governance requires one."""
    if app.status in CLOSED_STATUSES:
        raise GovernanceError("A decision is already recorded; reopen the application first.")
    if not run or run.application_version != app.version:
        raise GovernanceError("Run the workflow on the current version before recording a decision.")
    if pending_request(db, app.id):
        raise GovernanceError("A decision is already waiting for second approval.")
    level, two_person = requirements_for(action, run.final_status)
    if user.authority_level < level:
        raise GovernanceError(
            f"This needs underwriting authority level {level}; you have level {user.authority_level}.", 403)
    rationale = f"{reason_code}: {comment}"
    if not two_person:
        _apply(db, app, run, action, rationale, user.username)
        return {"outcome": "decided", "status": app.status}
    req = ApprovalRequest(application_id=app.id, run_id=run.id, application_version=app.version, action=action,
                          reason_code=reason_code, comment=comment, proposed_by=user.username)
    db.add(req)
    app.status = "PENDING_SECOND_APPROVAL"
    db.flush()
    return {"outcome": "pending_second_approval", "status": app.status, "approval_id": req.id,
            "approver_level": get_governance().four_eyes.approver_level}


def second_decision(db: Session, req: ApprovalRequest, user: User, approve: bool, comment: str) -> dict:
    g = get_governance()
    if req.status != "pending":
        raise GovernanceError(f"This request is already {req.status}.")
    if user.username == req.proposed_by:
        raise GovernanceError("Two-person rule: the proposer cannot approve their own request.", 403)
    if user.authority_level < g.four_eyes.approver_level:
        raise GovernanceError(f"Second approval needs authority level {g.four_eyes.approver_level}.", 403)
    app = req.application
    previous = app.status
    run = db.get(WorkflowRun, req.run_id)
    if app.version != req.application_version:
        req.status = "expired"
        app.status = "NEEDS_REEVALUATION"
    else:
        req.status = "approved" if approve else "rejected"
        if approve:
            _apply(db, app, run, req.action,
                   f"{req.reason_code}: {req.comment} | second approval by {user.username}: {comment}",
                   f"{req.proposed_by} + {user.username}")
        else:
            app.status = run.final_status
    req.decided_by, req.decided_at, req.decision_comment = user.username, utcnow(), comment
    db.add(HumanReview(application_id=app.id, run_id=run.id, action=f"second_approval_{req.status}",
                       reason_code=req.reason_code, comment=comment, reviewer=user.username,
                       reviewer_role=user.role, details={"approval_id": req.id, "proposed_by": req.proposed_by}))
    audit(db, actor=user.username, role=user.role, action=f"SECOND_APPROVAL_{req.status.upper()}",
          entity_type="application", entity_ref=app.application_number, previous={"status": previous},
          new={"status": app.status, "proposed_by": req.proposed_by, "action": req.action}, reason=comment)
    return {"approval_status": req.status, "status": app.status}


def expire_pending(db: Session, app: Application) -> None:
    req = pending_request(db, app.id)
    if req:
        req.status = "expired"
        req.decided_at = utcnow()


# ---------------------------------------------------------------- evidence follow-up
def open_evidence_request(db: Session, app: Application, items: list[str], requested_by: str,
                          requested_on: date | None = None) -> EvidenceRequest:
    g = get_governance().evidence
    today = requested_on or utcnow().date()
    close_evidence(db, app, "closed")
    req = EvidenceRequest(application_id=app.id, items=items, requested_by=requested_by,
                          reminder_due=today + timedelta(days=g.reminder_days),
                          due_date=today + timedelta(days=g.due_days))
    db.add(req)
    return req


def close_evidence(db: Session, app: Application, status: str) -> None:
    for req in db.scalars(select(EvidenceRequest).where(EvidenceRequest.application_id == app.id,
                                                        EvidenceRequest.status == "open")):
        req.status, req.closed_at = status, utcnow()


def evidence_state(req: EvidenceRequest, today: date | None = None) -> str:
    if req.status != "open":
        return req.status
    today = today or utcnow().date()
    if today > req.due_date:
        return "overdue"
    if today >= req.reminder_due:
        return "reminder_due"
    return "on_track"
