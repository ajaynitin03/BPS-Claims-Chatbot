"""Deterministic, configuration-driven scenario workflow engine.

Pure function of (WorkflowConfig, facts). No database, no LLM, no clock-dependent logic except timestamps,
so any stored run can be replayed from its facts snapshot + config snapshot and must reproduce identically.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.services.rules.conditions import _MISSING, evaluate, resolve
from app.services.rules.config_schema import Rule, Scenario, WorkflowConfig

SKIPPED = "SKIPPED_EARLY_TERMINATION"
NOT_REACHED = "NOT_REACHED"
ERROR = "ERROR"
_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\}")


@dataclass
class ExecutionResult:
    sequence: int
    scenario_id: str
    scenario_name: str
    outcome: str
    rule_id: str | None = None
    rule_version: str | None = None
    inputs_evaluated: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    reason: str = ""
    missing_information: list = field(default_factory=list)
    confidence: float | None = None
    next_destination: str | None = None
    human_review_required: bool = False
    counts_in_run: bool = True
    executed_at: datetime | None = None
    duration_ms: float | None = None

    def comparable(self) -> dict:
        """Fields that must be identical on replay (timestamps excluded)."""
        return {k: getattr(self, k) for k in (
            "scenario_id", "outcome", "rule_id", "rule_version", "inputs_evaluated", "evidence", "reason",
            "missing_information", "next_destination", "human_review_required")}


@dataclass
class RunResult:
    executions: list[ExecutionResult]
    transitions: list[dict]
    final_status: str
    final_reason: str
    terminated_early: bool
    termination_reason: str | None


def render(template: str, facts: dict) -> str:
    def sub(m: re.Match) -> str:
        v = resolve(facts, m.group(1))
        if isinstance(v, list):
            return ", ".join(str(x) for x in v) if v else "none"
        if v is None or v is _MISSING:
            return "unknown"
        return f"{v:,}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    return _PLACEHOLDER.sub(sub, template)


def _collect_list(facts: dict, paths: list[str]) -> list:
    out: list = []
    for p in paths:
        v = resolve(facts, p)
        if isinstance(v, list):
            out.extend(x for x in v if x not in out)
    return out


def _evidence(scenario: Scenario, facts: dict) -> tuple[list, float | None]:
    types = facts.get("derived", {}).get("required_documents", []) if scenario.evidence_documents == "required" \
        else scenario.evidence_documents
    by_type = facts.get("documents", {}).get("by_type", {})
    evidence, confs = [], []
    for t in types:
        d = by_type.get(t)
        if d:
            evidence.append({"type": "document", "doc_type": t, "ref": d.get("ref"),
                             "readability": d.get("readability"), "source": "submitted_document"})
            if d.get("min_confidence") is not None:
                confs.append(d["min_confidence"])
        else:
            evidence.append({"type": "document", "doc_type": t, "ref": None, "source": "not_submitted"})
    return evidence, (round(min(confs), 3) if confs else None)


def _select_rule(scenario: Scenario, facts: dict, product: str, trace: dict) -> Rule:
    for rule in scenario.rules:
        if rule.products and product not in rule.products:
            continue
        if evaluate(rule.when, facts, trace):  # type: ignore[arg-type]
            return rule
    return scenario.default


def _run_facts(executions: dict[str, ExecutionResult]) -> dict:
    counted = [e for e in executions.values() if e.counts_in_run]
    count = {o: 0 for o in ("PASS", "FAIL", "REFER", "PENDING_EVIDENCE", "NOT_APPLICABLE")}
    for e in counted:
        if e.outcome in count:
            count[e.outcome] += 1
    return {
        "count": count,
        "referred_scenarios": [e.scenario_id for e in counted if e.outcome == "REFER"],
        "pending_scenarios": [e.scenario_id for e in counted if e.outcome == "PENDING_EVIDENCE"],
        "failed_scenarios": [e.scenario_id for e in counted if e.outcome == "FAIL"],
    }


def run_workflow(config: WorkflowConfig, facts: dict, product: str) -> RunResult:
    scenarios = config.by_id()
    ordered = config.ordered()
    executions: dict[str, ExecutionResult] = {}
    transitions: list[dict] = []
    current: str | None = config.workflow.start
    terminal_status: str | None = None
    terminal_reason: str | None = None
    terminated_early = False
    steps = 0

    while current is not None:
        steps += 1
        if steps > config.workflow.max_steps:  # defensive; forward-only routing already guarantees termination
            raise RuntimeError("workflow exceeded max_steps")
        sc = scenarios[current]
        started = time.perf_counter()
        eval_facts = {**facts, "run": _run_facts(executions)}
        trace: dict[str, Any] = {}
        inputs = {p: (None if (v := resolve(eval_facts, p)) is _MISSING else v) for p in sc.required_inputs}

        if product not in sc.applies_to:
            res = ExecutionResult(sc.sequence, sc.id, sc.name, "NOT_APPLICABLE", rule_id=f"{sc.id}-APPLICABILITY",
                                  rule_version=config.workflow.version, inputs_evaluated={"product_line": product},
                                  reason=f"Scenario does not apply to product line '{product}' "
                                         f"(applies to: {', '.join(sc.applies_to)}).", counts_in_run=sc.counts_in_run)
        else:
            try:
                rule = _select_rule(sc, eval_facts, product, trace)
                evidence, conf = _evidence(sc, eval_facts)
                findings = _collect_list(eval_facts, rule.findings_from)
                if findings:
                    evidence.extend({"type": "finding", "detail": f} for f in findings)
                res = ExecutionResult(
                    sc.sequence, sc.id, sc.name, rule.outcome, rule_id=rule.rule_id, rule_version=rule.rule_version,
                    inputs_evaluated={**inputs, **{k: v for k, v in trace.items() if k not in inputs}},
                    evidence=evidence, reason=render(rule.reason, eval_facts),
                    missing_information=_collect_list(eval_facts, rule.missing_from), confidence=conf,
                    human_review_required=rule.outcome in sc.human_review_on, counts_in_run=sc.counts_in_run)
            except Exception as e:  # a broken rule must never crash the run silently
                res = ExecutionResult(sc.sequence, sc.id, sc.name, ERROR, reason=f"Rule evaluation error: {e}",
                                      human_review_required=True, counts_in_run=True)

        res.executed_at = datetime.now(timezone.utc)
        res.duration_ms = round((time.perf_counter() - started) * 1000, 3)
        executions[sc.id] = res

        t = sc.transitions.get(res.outcome) if res.outcome != ERROR else None
        if res.outcome == ERROR:
            terminal_status, terminal_reason = "HUMAN_REVIEW", f"{sc.id} could not be evaluated."
            nxt = None
        elif t and t.terminal:
            nxt = None
            terminal_status = t.final_status
            terminal_reason = render(t.reason, eval_facts) if t.reason else None
            terminated_early = sc.sequence < len(ordered)
        elif t and t.next:
            nxt = t.next
        else:
            later = [s for s in ordered if s.sequence > sc.sequence]
            nxt = later[0].id if later else None
        res.next_destination = nxt or "END"
        transitions.append({"from_node": sc.id, "to_node": nxt or "END", "outcome": res.outcome,
                            "reason": "configured transition" if t else "default: next scenario in catalogue"})
        current = nxt

    termination_reason = None
    run_facts = {**facts, "run": _run_facts(executions)}
    if terminal_status:
        final_status, final_reason = terminal_status, terminal_reason or "Terminal transition reached."
    else:
        final_status, final_reason = config.workflow.default_final_status, "No final status rule matched."
        for fr in config.workflow.final_status_rules:
            if evaluate(fr.when, run_facts):
                final_status, final_reason = fr.status, render(fr.reason, run_facts)
                break

    last_executed = max(executions.values(), key=lambda e: e.sequence)
    if terminated_early:
        termination_reason = (f"Workflow terminated after {last_executed.scenario_id} "
                              f"({last_executed.outcome}, rule {last_executed.rule_id} v{last_executed.rule_version}). "
                              f"{final_reason}")

    all_results: list[ExecutionResult] = []
    for s in ordered:
        if s.id in executions:
            all_results.append(executions[s.id])
        elif terminated_early and s.sequence > last_executed.sequence:
            all_results.append(ExecutionResult(s.sequence, s.id, s.name, SKIPPED, counts_in_run=False,
                                               reason=f"Not executed: workflow terminated early at "
                                                      f"{last_executed.scenario_id}."))
        else:
            all_results.append(ExecutionResult(s.sequence, s.id, s.name, NOT_REACHED, counts_in_run=False,
                                               reason="Not executed: bypassed by a configured routing transition."))
    return RunResult(all_results, transitions, final_status, final_reason, terminated_early, termination_reason)
