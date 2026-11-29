"""Request schemas (validated at the API boundary)."""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ProductLine = Literal["auto", "homeowners", "renters", "landlord", "life"]
ReasonCode = Literal["R00", "R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08"]
REASON_CODES = {
    "R00": "General processing action", "R01": "Value above authority threshold",
    "R02": "Claims history reached referral level", "R03": "Identity mismatch needs verification",
    "R04": "Cross-field contradiction", "R05": "Product ineligible for this synthetic product",
    "R06": "Potential duplicate", "R07": "Documentation outstanding", "R08": "Face amount above authority threshold",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ApplicantIn(Strict):
    first_name: str = Field(min_length=1, max_length=64)
    last_name: str = Field(min_length=1, max_length=64)
    date_of_birth: date | None = None
    email: str | None = Field(None, max_length=128)
    address_line: str | None = Field(None, max_length=256)
    city: str | None = Field(None, max_length=64)
    state: str | None = Field(None, max_length=8)
    postal_code: str | None = Field(None, max_length=16)


class ApplicationCreate(Strict):
    product_line: ProductLine
    priority: Literal["low", "normal", "high"] = "normal"
    applicant: ApplicantIn
    data: dict[str, Any] = Field(default_factory=dict)
    synthetic_attestation: bool


class FieldCorrection(Strict):
    path: str = Field(pattern=r"^(territory|exposure|coverage|prior_insurance|loss_history|risk|declarations)\.[a-z0-9_]{1,48}$")
    value: str | int | float | bool | list[dict[str, Any]] | None
    reason_code: ReasonCode
    comment: str = Field(min_length=3, max_length=1000)


class ReviewAction(Strict):
    action: Literal["approve_simulated", "decline_simulated", "request_information", "add_note", "reopen"]
    reason_code: ReasonCode
    comment: str = Field(min_length=3, max_length=1000)


class ApprovalDecision(Strict):
    approve: bool
    comment: str = Field(min_length=3, max_length=1000)


class SimulationRequest(Strict):
    changes: dict[str, str | int | float | bool | None] = Field(default_factory=dict, max_length=40)
    ignore_documents: list[str] = Field(default_factory=list, max_length=20)
    assume_documents_consistent: bool = False


class ClaimReviewAction(Strict):
    action: Literal["request_documents", "refer_to_adjuster", "add_note"]
    reason_code: ReasonCode
    comment: str = Field(min_length=3, max_length=1000)


class ExtractionReview(Strict):
    action: Literal["accept", "reject", "correct"]
    value: str | None = Field(None, max_length=500)
    reason_code: ReasonCode = "R00"
    comment: str = Field("", max_length=1000)


class CopilotQuestion(Strict):
    question: str = Field(min_length=3, max_length=500)
    product_line: ProductLine | None = None
    application_number: str | None = Field(None, max_length=32)
    claim_number: str | None = Field(None, max_length=32)


class ChatCreate(Strict):
    case_ref: str | None = Field(None, max_length=32)


class ChatUpdate(Strict):
    title: str | None = Field(None, min_length=1, max_length=120)
    pinned: bool | None = None


class ChatSend(Strict):
    content: str = Field("", max_length=8000)
    attachment_ids: list[int] = Field(default_factory=list, max_length=4)
    edit_message_id: int | None = None
    worksheet_id: int | None = None


class ChatFeedback(Strict):
    feedback: Literal["up", "down"] | None = None
    action_done: bool = False


class WorksheetCreate(Strict):
    case_ref: str = Field(min_length=2, max_length=48)
    product_line: ProductLine | None = None


class StepUpdate(Strict):
    state: Literal["", "ok", "doubt", "pending", "risk", "fast"]
    note: str = Field("", max_length=500)


class FlagCreate(Strict):
    step: int = Field(ge=1, le=16)
    note: str = Field(min_length=3, max_length=500)


class HandoverCreate(Strict):
    note: str = Field("", max_length=500)
    confirm_open: bool = False


class ClaimCreate(Strict):
    claim_type: str = Field(max_length=48)
    claimant_name: str = Field(min_length=1, max_length=128)
    policy_number: str = Field(min_length=3, max_length=32)
    loss_date: date
    data: dict[str, Any] = Field(default_factory=dict)
    synthetic_attestation: bool
