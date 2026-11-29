"""Pydantic models for workflow / product / claims configuration files, plus load-time validation."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.rules.conditions import ConditionError, validate_condition

ScenarioOutcome = Literal["PASS", "FAIL", "REFER", "PENDING_EVIDENCE", "NOT_APPLICABLE"]
EXECUTABLE_OUTCOMES = ("PASS", "FAIL", "REFER", "PENDING_EVIDENCE", "NOT_APPLICABLE")
PRODUCT_LINES = ("auto", "homeowners", "renters", "landlord", "life")
SYNTHETIC_DESIGNATION = "SYNTHETIC DEMONSTRATION DATA — NOT ACTUAL USSA POLICY OR UNDERWRITING RULES."


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _check_cond(v: Any, where: str) -> Any:
    try:
        validate_condition(v, where)
    except ConditionError as e:
        raise ValueError(str(e)) from e
    return v


class Rule(Strict):
    rule_id: str
    rule_version: str
    products: list[str] | None = None
    when: dict | None = None  # None only allowed for the default rule
    outcome: ScenarioOutcome
    reason: str
    missing_from: list[str] = Field(default_factory=list)  # list-valued facts reported as missing information
    findings_from: list[str] = Field(default_factory=list)  # list-valued facts reported as findings

    @field_validator("when")
    @classmethod
    def _v_when(cls, v):  # noqa: ANN001
        return v if v is None else _check_cond(v, "rule.when")


class Transition(Strict):
    next: str | None = None
    terminal: bool = False
    final_status: str | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def _v(self):
        if self.terminal and self.next:
            raise ValueError("transition cannot be both terminal and have next")
        if self.final_status and not self.terminal:
            raise ValueError("final_status only allowed on terminal transitions")
        return self


class Scenario(Strict):
    id: str
    sequence: int
    name: str
    purpose: str
    applies_to: list[str]
    required_inputs: list[str] = Field(default_factory=list)
    evidence_documents: list[str] | Literal["required"] = Field(default_factory=list)
    counts_in_run: bool = True  # False for non-adverse gates (e.g. fast-track not met)
    human_review_on: list[ScenarioOutcome] = Field(default_factory=lambda: ["REFER"])
    rules: list[Rule]
    default: Rule
    transitions: dict[ScenarioOutcome, Transition] = Field(default_factory=dict)

    @field_validator("applies_to")
    @classmethod
    def _v_products(cls, v):  # noqa: ANN001
        bad = set(v) - set(PRODUCT_LINES)
        if bad:
            raise ValueError(f"unknown product lines {bad}")
        return v

    @model_validator(mode="after")
    def _v(self):
        for r in self.rules:
            if r.when is None:
                raise ValueError(f"{self.id}/{r.rule_id}: non-default rules need 'when'")
            if r.products and set(r.products) - set(self.applies_to):
                raise ValueError(f"{self.id}/{r.rule_id}: rule products outside scenario applies_to")
        if self.default.when is not None:
            raise ValueError(f"{self.id}: default rule must not have 'when'")
        return self


class FinalStatusRule(Strict):
    when: dict
    status: str
    reason: str

    @field_validator("when")
    @classmethod
    def _v_when(cls, v):  # noqa: ANN001
        return _check_cond(v, "final_status_rules.when")


class WorkflowMeta(Strict):
    id: str
    name: str
    version: str
    effective_date: date
    synthetic: bool
    designation: str
    start: str
    max_steps: int = 50
    final_status_rules: list[FinalStatusRule]
    default_final_status: str

    @field_validator("designation")
    @classmethod
    def _v_designation(cls, v):  # noqa: ANN001
        if "SYNTHETIC" not in v.upper():
            raise ValueError("synthetic configurations must carry the synthetic designation")
        return v


class WorkflowConfig(Strict):
    workflow: WorkflowMeta
    scenarios: list[Scenario]

    @model_validator(mode="after")
    def _v_graph(self):
        ids = [s.id for s in self.scenarios]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate scenario ids")
        seqs = [s.sequence for s in self.scenarios]
        if sorted(seqs) != list(range(1, len(seqs) + 1)):
            raise ValueError("scenario sequences must be 1..N without gaps")
        if self.workflow.start not in ids:
            raise ValueError(f"start scenario {self.workflow.start} not defined")
        order = {s.id: s.sequence for s in self.scenarios}
        for s in self.scenarios:
            for outcome, t in s.transitions.items():
                if t.next is not None:
                    if t.next not in ids:
                        raise ValueError(f"{s.id}.{outcome} -> unknown scenario {t.next}")
                    # Forward-only routing guarantees termination (no cycles) for this demo engine.
                    if order[t.next] <= s.sequence:
                        raise ValueError(f"{s.id}.{outcome} -> {t.next}: backward transitions are not permitted")
        return self

    def by_id(self) -> dict[str, Scenario]:
        return {s.id: s for s in self.scenarios}

    def ordered(self) -> list[Scenario]:
        return sorted(self.scenarios, key=lambda s: s.sequence)


class NamedCheck(Strict):
    id: str
    description: str
    violation: dict

    @field_validator("violation")
    @classmethod
    def _v(cls, v):  # noqa: ANN001
        return _check_cond(v, "check.violation")


class FieldComparison(Strict):
    id: str
    label: str
    app_fact: str
    doc_type: str
    doc_field: str
    compare: Literal["exact", "normalized", "name", "date", "number"] = "normalized"


class ConditionalDocument(Strict):
    doc_type: str
    when: dict

    @field_validator("when")
    @classmethod
    def _v(cls, v):  # noqa: ANN001
        return _check_cond(v, "conditional_documents.when")


class ProductConfig(Strict):
    product_line: str
    display_name: str
    synthetic: bool
    version: str
    supported_states: list[str]
    required_fields: list[str]
    territory_fields: list[str]
    exposure_fields: list[str]
    prior_insurance_fields: list[str]
    loss_disclosure_fields: list[str]
    risk_fields: list[str]
    required_documents: list[str]
    conditional_documents: list[ConditionalDocument] = Field(default_factory=list)
    identity_documents: list[str]
    ownership_documents: list[str]
    duplicate_asset_fact: str | None = None
    identity_checks: list[FieldComparison] = Field(default_factory=list)
    ownership_checks: list[FieldComparison] = Field(default_factory=list)
    cross_checks: list[FieldComparison] = Field(default_factory=list)
    eligibility_checks: list[NamedCheck] = Field(default_factory=list)
    exposure_checks: list[NamedCheck] = Field(default_factory=list)
    coverage_checks: list[NamedCheck] = Field(default_factory=list)
    referral_triggers: list[NamedCheck] = Field(default_factory=list)
    form_fields: list[dict] = Field(default_factory=list)  # UI hints for case creation

    @field_validator("product_line")
    @classmethod
    def _v_pl(cls, v):  # noqa: ANN001
        if v not in PRODUCT_LINES:
            raise ValueError(f"unknown product line {v}")
        return v


class ClaimTypeConfig(Strict):
    claim_type: str
    product_line: str
    display_name: str
    required_documents: list[str]
    conditional_documents: list[ConditionalDocument] = Field(default_factory=list)
    required_fields: list[str]
    guidance_doc_ids: list[str] = Field(default_factory=list)


class ClaimsConfig(Strict):
    version: str
    synthetic: bool
    designation: str
    claim_types: list[ClaimTypeConfig]


def canonical_hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


def load_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)  # safe_load: no arbitrary object construction
