"""The human side of a case: story moments, the care score, and the rule that care never changes pass or fail."""
import pytest

from app.services.kc import library as kclib
from app.services.simulator import config, engine
from tests.test_simulator import act, perfect_events, start

STORIES = ["eleanor_ring", "priya_first_ring", "hartley_heirlooms"]
KC_ID = "KC-VPP-NAR-001"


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


@pytest.mark.parametrize("sid", STORIES)
def test_stories_are_well_formed_and_hide_their_scores(sid):
    sc = config.scenarios()[sid]
    assert sc.story and len(sc.story["moments"]) >= 2 and sc.story["purpose"]
    assert config.STORY_ASSUMPTION in sc.assumptions
    public = str(sc.story_public()) + str([sc.moment_public(m["id"]) for m in sc.story["moments"]])
    assert "care" not in public and "why" not in public
    for m in sc.story["moments"]:
        assert len({c["care"] for c in m["choices"]}) >= 2  # the choices are not all alike


@pytest.mark.parametrize("sid", STORIES)
@pytest.mark.parametrize("seed", [0, 7, 99])
def test_a_perfect_run_with_the_kindest_answers_scores_full_care_and_passes(sid, seed):
    sc = config.scenario_for(sid, seed)
    r = grade(sc, with_moments(sc, best(sc)))
    assert r["passed"] and r["score"] == 100 and r["care"]["score"] == 100 and r["care"]["label"] == "Steady and kind"


@pytest.mark.parametrize("sid", STORIES)
def test_care_never_changes_the_pass_or_the_score(sid):
    sc = config.scenarios()[sid]
    kind, cold = grade(sc, with_moments(sc, best(sc))), grade(sc, with_moments(sc, worst(sc)))
    assert cold["care"]["score"] == 0 and cold["care"]["label"] == "Needs another look"
    assert (cold["score"], cold["passed"]) == (kind["score"], kind["passed"]) == (100, True)


@pytest.mark.parametrize("sid", STORIES)
def test_perfect_process_with_no_moments_answered_still_passes_with_zero_care(sid):
    sc = config.scenarios()[sid]
    r = grade(sc, perfect_events(sc))
    assert r["passed"] and r["care"]["score"] == 0 and not any(m["answered"] for m in r["care"]["moments"])


def test_a_failed_process_is_not_rescued_by_kindness():
    sc = config.scenarios()["eleanor_ring"]
    events = [(a, v) for a, v in with_moments(sc, best(sc)) if a != "worklist.take_action"]
    r = grade(sc, events)
    assert not r["passed"] and r["care"]["score"] == 100


def test_plain_scenarios_have_no_story():
    sc = config.scenarios()["clean_renewal"]
    assert sc.story is None and sc.story_public() is None and grade(sc, perfect_events(sc))["care"] is None
    assert "story" not in sc.card()


def test_a_moment_only_opens_after_its_step_and_the_first_answer_stands():
    sc = config.scenarios()["eleanor_ring"]
    state = engine.State()
    assert engine.pending_moment(sc, state) is None
    err = engine.moment_error(sc, state, {"moment": "start", "choice": "a"})
    assert err and "not happened" in err
    for action, value in perfect_events(sc)[:5]:  # up to and including document.open
        engine.apply_action(sc, state, action, value)
    assert engine.pending_moment(sc, state)["id"] == "start"
    engine.apply_action(sc, state, engine.MOMENT_ACTION, {"moment": "start", "choice": "c"})
    engine.apply_action(sc, state, engine.MOMENT_ACTION, {"moment": "start", "choice": "a"})  # ignored
    assert state.moments == {"start": "c"} and engine.pending_moment(sc, state) is None
    assert state.wrong_actions == 0  # a moment is never an action outside the process


def test_the_story_keeps_its_person_whatever_the_seed():
    for seed in (0, 5, 123456):
        sc = config.scenario_for("eleanor_ring", seed)
        assert sc.public["member"]["name"] == "Whitfield, Eleanor" and sc.public["member"]["age"] == 71
    other = config.scenario_for("clean_renewal", 5)
    assert other.public["member"]["name"] != "Test, Name"  # plain cases still get a new person each time


@pytest.mark.parametrize("bad", ["missing_after", "one_choice", "no_best"])
def test_a_broken_story_stops_the_application_with_a_clear_message(bad):
    import copy
    sc = copy.deepcopy(config._raws(str(config.get_settings().configuration_dir / "simulator"))["eleanor_ring"][1])  # noqa: SLF001
    ids = [i.id for i in config.scenarios()["eleanor_ring"].items]
    if bad == "missing_after":
        sc["story"]["moments"][0]["after"] = "no_such_step"
    elif bad == "one_choice":
        sc["story"]["moments"][0]["choices"] = sc["story"]["moments"][0]["choices"][:1]
    else:
        for c in sc["story"]["moments"][0]["choices"]:
            c["care"] = min(c["care"], 1)
    with pytest.raises(config.SimConfigError):
        config._story(sc, ids)  # noqa: SLF001


# ---- over the API ---------------------------------------------------------------------------------------------

def moment_body(m, choice):
    return {"moment": m, "choice": choice}


def test_the_api_offers_moments_in_order_and_rejects_bad_answers(client):
    h, r = start(client, scenario="eleanor_ring", mode="practice", seed=0)
    view = r.json()
    ref = view["ref"]
    assert view["story"]["who"] == "Eleanor Whitfield, 71" and view["pending_moment"] is None
    assert "care" not in str(view)
    sc = config.scenarios()["eleanor_ring"]
    first_moment = None
    for action, value in perfect_events(sc):
        reply = act(client, h, ref, action, value)
        if reply.get("pending_moment"):
            first_moment = reply["pending_moment"]
            break
    assert first_moment["id"] == "start" and len(first_moment["choices"]) == 4
    assert "care" not in str(first_moment) and "why" not in str(first_moment)
    assert client.get(f"/api/sim/sessions/{ref}", headers=h).json()["pending_moment"]["id"] == "start"  # survives a reload
    bad = client.post(f"/api/sim/sessions/{ref}/actions", headers=h, json={"action": "story.moment", "value": moment_body("start", "z")})
    assert bad.status_code == 422
    early = client.post(f"/api/sim/sessions/{ref}/actions", headers=h, json={"action": "story.moment", "value": moment_body("phone", "a")})
    assert early.status_code == 422
    ok = client.post(f"/api/sim/sessions/{ref}/actions", headers=h, json={"action": "story.moment", "value": moment_body("start", "c")}).json()
    assert ok["moment_feedback"]["care"] == 0 and ok["moment_feedback"]["best"] and ok["pending_moment"] is None
    again = client.post(f"/api/sim/sessions/{ref}/actions", headers=h, json={"action": "story.moment", "value": moment_body("start", "a")})
    assert again.status_code == 422


def test_in_a_test_the_reasons_wait_until_the_result(client):
    h, r = start(client, scenario="priya_first_ring", mode="test", seed=0)
    ref = r.json()["ref"]
    sc = config.scenarios()["priya_first_ring"]
    final = None
    for action, value in perfect_events(sc):
        reply = act(client, h, ref, action, value)
        if reply.get("pending_moment"):
            mid = reply["pending_moment"]["id"]
            r = client.post(f"/api/sim/sessions/{ref}/actions", headers=h,
                            json={"action": "story.moment", "value": moment_body(mid, "a")}).json()
            assert "moment_feedback" not in r
            reply = r
        final = reply
    result = final["result"]
    assert result["passed"] and result["care"]["score"] == 100 and result["care"]["purpose"]
    assert client.get(f"/api/sim/sessions/{ref}/result", headers=h).json()["care"]["moments"][0]["why"]
    timeline = client.get(f"/api/sim/sessions/{ref}/replay", headers=h).json()["timeline"]
    assert any(t["label"] == "Answered a moment in the story" for t in timeline)
