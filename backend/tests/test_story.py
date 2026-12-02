"""The optional "moments" layer of a case: choices scored separately as care, never changing pass or fail.

No bundled scenario uses it now (the story cases were retired), so these tests attach a neutral, made-up moment to a
plain scenario and check that the layer still behaves if a case ever carries one."""
import dataclasses

import pytest

from app.services.kc import library as kclib
from app.services.simulator import config, engine
from tests.test_simulator import perfect_events

KC_ID = "KC-VPP-NAR-001"


def _choices():
    return [
        {"id": "a", "care": 2, "text": "Check the due date first.", "why": "Good habit."},
        {"id": "b", "care": 1, "text": "Check it later.", "why": "Fine, but later."},
        {"id": "c", "care": 0, "text": "Skip it.", "why": "Not recommended."},
    ]


def made_up(seed=0):
    """A plain case with two neutral moments attached. Returns the scenario and its step ids."""
    sc = config.scenario_for("clean_renewal", seed)
    ids = [i.id for i in sc.items]
    story = {"who": "Test member", "headline": "A made-up case", "briefing": ["A made-up briefing."], "purpose": "Test.",
             "moments": [{"id": "m1", "after": ids[2], "prompt": "First moment?", "choices": _choices()},
                         {"id": "m2", "after": ids[4], "prompt": "Second moment?", "choices": _choices()}]}
    config._story({"id": "clean_renewal", "story": story}, ids)  # noqa: SLF001
    return dataclasses.replace(sc, story=story)


def with_moments(sc, picks):
    """A perfect run with each moment answered right after the step it follows. picks: moment id -> choice id."""
    events = []
    for it, (action, value) in zip(sc.items, perfect_events(sc), strict=True):
        events.append((action, value))
        for m in sc.story["moments"]:
            if m["after"] == it.id:
                events.append((engine.MOMENT_ACTION, {"moment": m["id"], "choice": picks[m["id"]]}))
    return events


def best(sc):
    return {m["id"]: max(m["choices"], key=lambda c: c["care"])["id"] for m in sc.story["moments"]}


def worst(sc):
    return {m["id"]: min(m["choices"], key=lambda c: c["care"])["id"] for m in sc.story["moments"]}


def grade(sc, events):
    return engine.grade(sc, engine.replay(sc, events), kclib.get(KC_ID))


def test_no_bundled_scenario_carries_a_story():
    assert all(sc.story is None for sc in config.scenarios().values())


def test_a_perfect_run_with_the_best_answers_scores_full_care_and_passes():
    sc = made_up()
    r = grade(sc, with_moments(sc, best(sc)))
    assert r["passed"] and r["score"] == 100 and r["care"]["score"] == 100


def test_care_never_changes_the_pass_or_the_score():
    sc = made_up()
    kind, cold = grade(sc, with_moments(sc, best(sc))), grade(sc, with_moments(sc, worst(sc)))
    assert cold["care"]["score"] == 0
    assert (cold["score"], cold["passed"]) == (kind["score"], kind["passed"]) == (100, True)


def test_perfect_process_with_no_moments_answered_still_passes_with_zero_care():
    sc = made_up()
    r = grade(sc, perfect_events(sc))
    assert r["passed"] and r["care"]["score"] == 0 and not any(m["answered"] for m in r["care"]["moments"])


def test_a_failed_process_is_not_rescued_by_kindness():
    sc = made_up()
    events = [(a, v) for a, v in with_moments(sc, best(sc)) if a != "worklist.take_action"]
    r = grade(sc, events)
    assert not r["passed"] and r["care"]["score"] == 100


def test_plain_scenarios_have_no_story():
    sc = config.scenarios()["clean_renewal"]
    assert sc.story is None and sc.story_public() is None and grade(sc, perfect_events(sc))["care"] is None
    assert "story" not in sc.card()


def test_a_moment_only_opens_after_its_step_and_the_first_answer_stands():
    sc = made_up()
    state = engine.State()
    assert engine.pending_moment(sc, state) is None
    err = engine.moment_error(sc, state, {"moment": "m1", "choice": "a"})
    assert err and "not happened" in err
    n = [i.id for i in sc.items].index(sc.story["moments"][0]["after"]) + 1
    for action, value in perfect_events(sc)[:n]:
        engine.apply_action(sc, state, action, value)
    assert engine.pending_moment(sc, state)["id"] == "m1"
    engine.apply_action(sc, state, engine.MOMENT_ACTION, {"moment": "m1", "choice": "c"})
    engine.apply_action(sc, state, engine.MOMENT_ACTION, {"moment": "m1", "choice": "a"})  # ignored
    assert state.moments == {"m1": "c"} and engine.pending_moment(sc, state) is None
    assert state.wrong_actions == 0  # a moment is never an action outside the process


@pytest.mark.parametrize("bad", ["missing_after", "one_choice", "no_best"])
def test_a_broken_story_stops_the_application_with_a_clear_message(bad):
    sc = made_up()
    story = {**sc.story, "moments": [dict(m, choices=[dict(c) for c in m["choices"]]) for m in sc.story["moments"]]}
    ids = [i.id for i in sc.items]
    if bad == "missing_after":
        story["moments"][0]["after"] = "no_such_step"
    elif bad == "one_choice":
        story["moments"][0]["choices"] = story["moments"][0]["choices"][:1]
    else:
        for c in story["moments"][0]["choices"]:
            c["care"] = min(c["care"], 1)
    with pytest.raises(config.SimConfigError):
        config._story({"id": "x", "story": story}, ids)  # noqa: SLF001
