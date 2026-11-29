import copy

import pytest
from pydantic import ValidationError

from app.services.rules.conditions import ConditionError, evaluate, validate_condition
from app.services.rules.config_schema import WorkflowConfig
from app.services.rules.engine import NOT_REACHED, SKIPPED, run_workflow
from app.services.rules.facts import derive_facts
from app.services.synthetic.adapters import to_fact_inputs


def run_for(app, apps, registry, config=None):
    facts = derive_facts(to_fact_inputs(app, apps, registry), registry.products[app.product_line])
    return run_workflow(config or registry.workflow, facts, app.product_line), facts


def by_number(apps, number):
    return next(a for a in apps if a.application_number == number)


def outcomes(result):
    return {e.scenario_id: e.outcome for e in result.executions}


def test_fast_track_terminates_and_skips_remaining_15(synthetic_apps, registry):
    result, _ = run_for(by_number(synthetic_apps, "APP-DEMO-01"), synthetic_apps, registry)
    o = outcomes(result)
    assert result.final_status == "SIMULATED_FAST_TRACK_PASS" and result.terminated_early
    assert o["S01"] == "PASS"
    assert [o[f"S{i:02d}"] for i in range(2, 17)] == [SKIPPED] * 15
    assert "UW-S01-AUTO" in result.termination_reason


def test_scenario1_not_met_is_non_adverse_and_runs_all_16(synthetic_apps, registry):
    result, _ = run_for(by_number(synthetic_apps, "APP-DEMO-02"), synthetic_apps, registry)
    o = outcomes(result)
    assert o["S01"] == "FAIL" and not result.terminated_early
    assert SKIPPED not in o.values() and len(o) == 16
    assert result.final_status == "READY_FOR_UNDERWRITER"


def test_missing_evidence_pends_without_any_adverse_fail(synthetic_apps, registry):
    result, facts = run_for(by_number(synthetic_apps, "APP-DEMO-03"), synthetic_apps, registry)
    o = outcomes(result)
    assert result.final_status == "AWAITING_EVIDENCE"
    assert facts["derived"]["missing_documents"] == ["lease_agreement"]
    assert o["S12"] == o["S16"] == "PENDING_EVIDENCE"
    assert [k for k, v in o.items() if v == "FAIL"] == ["S01"]  # only the non-adverse gate


def test_contradiction_refers_and_names_fields(synthetic_apps, registry):
    result, _ = run_for(by_number(synthetic_apps, "APP-DEMO-04"), synthetic_apps, registry)
    s14 = next(e for e in result.executions if e.scenario_id == "S14")
    assert s14.outcome == "REFER" and s14.human_review_required
    assert "XC-AUTO-01" in s14.reason
    assert result.final_status == "HUMAN_REVIEW"


def test_conditional_jump_marks_not_reached_and_never_auto_declines(synthetic_apps, registry):
    app = next(a for a in synthetic_apps if a.archetype == "ineligible" and a.product_line == "auto")
    result, _ = run_for(app, synthetic_apps, registry)
    o = outcomes(result)
    assert o["S04"] == "FAIL" and o["S05"] == o["S14"] == NOT_REACHED
    assert o["S15"] == "REFER"
    assert result.final_status == "HUMAN_DECLINE_REVIEW"


def test_product_applicability(synthetic_apps, registry):
    app = next(a for a in synthetic_apps if a.product_line == "life" and a.archetype == "clean_full")
    result, _ = run_for(app, synthetic_apps, registry)
    assert outcomes(result)["S10"] == "NOT_APPLICABLE"


def test_terminal_behaviour_is_configuration_not_code(synthetic_apps, registry):
    raw = copy.deepcopy(registry.workflow_raw["workflow"])
    raw["scenarios"][0]["transitions"]["PASS"] = {"next": "S15", "terminal": False}
    config = WorkflowConfig.model_validate(raw)
    result, _ = run_for(by_number(synthetic_apps, "APP-DEMO-01"), synthetic_apps, registry, config)
    o = outcomes(result)
    assert not result.terminated_early and o["S02"] == NOT_REACHED and o["S15"] == "PASS"


@pytest.mark.parametrize("mutate", [
    lambda r: r["scenarios"][1]["transitions"].update({"PASS": {"next": "S01"}}),  # backward -> cycle
    lambda r: r["scenarios"][1]["transitions"].update({"PASS": {"next": "S99"}}),  # unknown target
    lambda r: r["scenarios"][1]["rules"][0]["when"].update({"op": "exec"}),  # unknown operator
    lambda r: r["scenarios"][1]["rules"][0].update({"outcome": "APPROVE"}),  # unknown outcome
    lambda r: r["workflow"].update({"designation": "Real rules"}),  # missing synthetic label
])
def test_invalid_configuration_is_rejected(registry, mutate):
    raw = copy.deepcopy(registry.workflow_raw["workflow"])
    mutate(raw)
    with pytest.raises(ValidationError):
        WorkflowConfig.model_validate(raw)


def test_condition_language_is_closed():
    for bad in ({"fact": "__class__.mro()", "op": "eq", "value": 1}, {"eval": "1+1"},
                {"fact": "a", "op": "eq"}, {"all": []}):
        with pytest.raises(ConditionError):
            validate_condition(bad)
    assert evaluate({"fact": "a.b", "op": "lte", "value": 5}, {"a": {}}) is False  # unknown never satisfies


def test_illegible_document_is_evidence_gap_not_contradiction(synthetic_apps, registry):
    for app in (a for a in synthetic_apps if a.archetype == "illegible_document"):
        result, facts = run_for(app, synthetic_apps, registry)
        assert facts["derived"]["illegible_documents"]
        assert not facts["derived"]["contradictions"]
        assert result.final_status == "AWAITING_EVIDENCE"


def test_evaluation_all_synthetic_cases_match_expected(synthetic_apps, registry):
    """Workflow correctness over the labelled dataset (labels come from archetype intent, not the engine)."""
    assert len(synthetic_apps) >= 100
    wrong = []
    for app in synthetic_apps:
        result, _ = run_for(app, synthetic_apps, registry)
        if result.final_status != app.expected_final_status:
            wrong.append((app.application_number, app.archetype, result.final_status))
    assert not wrong, wrong


def test_duplicates_detected_both_directions(synthetic_apps, registry):
    dups = [a for a in synthetic_apps if a.archetype == "duplicate"]
    assert len(dups) == 10
    for app in dups:
        result, facts = run_for(app, synthetic_apps, registry)
        assert facts["derived"]["all_duplicates"] and outcomes(result)["S13"] == "REFER"
