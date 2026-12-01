"""KC library, simulator scoring and the simulator API."""
import pytest

from app.services.kc import library as kclib
from app.services.simulator import config, engine
from tests.conftest import headers

KC_ID = "KC-VPP-NAR-001"


def perfect_events(scenario):
    events = []
    for it in scenario.items:
        value = {k: engine.describe(v) for k, v in it.expect.items()} or None
        events.append((it.action, value))
    return events


def run(scenario, events):
    return engine.grade(scenario, engine.replay(scenario, events), kclib.get(KC_ID))


# ---- the KC and the answer key ----------------------------------------------------------------------------

def test_kc_library_loads_without_errors():
    kc = kclib.get(KC_ID)
    assert kc and kc.numbers()[:3] == [1, 2, 3] and 21 in kc.numbers() and 11 not in kc.numbers()
    assert "Reach Us Out" in kc.step_text(14) and "Continue to Step 15" in kc.step_text(14)  # wording kept as sent
    assert len(kclib.library()) >= 4


def test_answer_key_agrees_with_the_kc():
    config.check()  # raises if a scenario names a missing KC step or a KC step is never checked
    assert not config.validate_against_kc(config.scenarios(), kclib.get(KC_ID))


def test_kc_search_finds_the_right_article_among_decoys():
    top = kclib.search("member number mismatch rescan")[0]
    assert top["kc_id"] == KC_ID and top["snippet"].startswith("Step 7")
    assert {h["kc_id"] for h in kclib.search("renewal")} >= {KC_ID, "KC-AO-NAR-003"}
    assert kclib.search("zzzz nothing") == []


def test_kc_chunks_give_one_passage_per_step_and_screen():
    chunks = dict(kclib.chunks(kclib.get(KC_ID)))
    assert "Step 7" in chunks and "Member Number does not match" in chunks["Step 7"]
    assert any(h.startswith("Screen 4") and "Internal" in t for h, t in chunks.items())


# ---- scoring ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sid", list(config.scenarios()))
def test_a_perfect_run_passes_every_scenario(sid):
    sc = config.scenarios()[sid]
    result = run(sc, perfect_events(sc))
    assert result["score"] == 100 and result["passed"] and result["completed"] and not result["critical_failed"]


def test_wrong_decision_on_a_critical_step_fails_even_with_a_high_score():
    sc = config.scenarios()["clean_renewal"]
    ev = perfect_events(sc)
    names = [a for a, _ in ev]
    ev[names.index("decision.address_match")] = ("decision.address_match", {"result": "mismatch"})
    r = run(sc, ev)
    assert r["score"] >= 80 and not r["passed"] and r["failed_on_critical"] and "address_check" in r["critical_failed"]


def test_wrong_channel_loses_points_but_is_not_critical():
    sc = config.scenarios()["clean_renewal"]
    ev = perfect_events(sc)
    ev[6] = ("account.channel", {"channel": "Telephone Inbound"})
    r = run(sc, ev)
    row = next(i for i in r["items"] if i["id"] == "channel")
    assert row["status"] == "incorrect" and r["passed"] and r["score"] < 100
    assert row["kc"][0]["step"] == 10 and row["expected"] == {"channel": "Internal"}


def test_skipping_a_step_is_marked_and_costs_its_weight():
    sc = config.scenarios()["clean_renewal"]
    ev = [e for e in perfect_events(sc) if e[0] != "document.open"]
    r = run(sc, ev)
    assert next(i for i in r["items"] if i["id"] == "document_open")["status"] == "skipped" and r["score"] < 100


def test_actions_outside_the_process_cost_points_and_repeats_do_not():
    sc = config.scenarios()["clean_renewal"]
    ev = perfect_events(sc)
    stray = run(sc, [ev[0], ("bogus.click", None)] + ev[1:])
    assert stray["wrong_actions"] == 1 and stray["score"] == 98
    repeat = run(sc, [ev[0], ev[0]] + ev[1:])
    assert repeat["score"] == 100 and repeat["wrong_actions"] == 0
    many = run(sc, [("x.y", None)] * 30 + ev)
    assert many["penalty"] == 20  # capped


def test_odoc_comment_close_but_not_exact_earns_half_credit():
    sc = config.scenarios()["clean_renewal"]
    ev = perfect_events(sc)
    i = [a for a, _ in ev].index("odoc.submit")
    value = dict(ev[i][1])
    value["notes"] = "Renewal completed successfully for Policy #12A. Rating factors updated and renewal submitted."
    ev[i] = ("odoc.submit", value)
    row = next(r for r in run(sc, ev)["items"] if r["id"] == "odoc_submit")
    assert row["status"] == "partial" and 0 < row["earned"] < row["weight"]
    value["notes"] = "Done."
    ev[i] = ("odoc.submit", value)
    assert next(r for r in run(sc, ev)["items"] if r["id"] == "odoc_submit")["fields"]["notes"] == 0.0


def test_pass_mark_comes_from_the_configuration():
    sc = config.scenarios()["clean_renewal"]
    assert sc.scoring["pass_mark"] == 80 and sc.scoring["critical_steps_fail_run"] is True


def test_system_effects_do_not_depend_on_being_right():
    sc = config.scenarios()["clean_renewal"]
    phys = sc.public["addresses"]["physical"]
    good = engine.effect_for(sc, "iso.lookup", {"line1": phys["line1"].upper(), "city": phys["city"], "state": "ca", "zip": phys["zip"]})
    assert good["results"]["fire_department_distance"] == "2.4"
    assert engine.effect_for(sc, "iso.lookup", {"line1": "1 Wrong Rd"}) == {"not_found": True}
    assert engine.effect_for(config.scenarios()["system_error"], "rating.update", {})["error"].startswith("ERR-5003")
    assert engine.effect_for(config.scenarios()["member_number_mismatch"], "document.rescan", None) == {"document_member_no": "98765432"}


# ---- API --------------------------------------------------------------------------------------------------

def start(client, user="trainee.demo", scenario="clean_renewal", mode="test"):
    h = headers(user)
    r = client.post("/api/sim/sessions", json={"scenario_id": scenario, "mode": mode}, headers=h)
    return h, r


def act(client, h, ref, action, value=None):
    r = client.post(f"/api/sim/sessions/{ref}/actions", json={"action": action, "value": value}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_only_trainees_and_reviewers_can_use_the_simulator(client):
    for user in ("processor.demo", "underwriter.demo"):
        h = headers(user)
        assert client.get("/api/sim/scenarios", headers=h).status_code == 403
        assert client.get("/api/kc/search?q=renewal", headers=h).status_code == 200  # the KC is for everyone
    h = headers("trainee.demo")
    listed = client.get("/api/sim/scenarios", headers=h).json()
    assert len(listed["scenarios"]) == 5 and listed["modes"] == ["guided", "practice", "test"]


def test_the_answer_key_is_never_sent_to_the_browser(client):
    h, r = start(client)
    body = r.json()
    text = r.text
    assert r.status_code == 200 and "hidden" not in body and "fire_department" not in text
    assert "Springfield Fire Dept" not in text and "ERR-5003" not in text and "callouts" not in body
    page = client.get("/api/kc/" + KC_ID, headers=h).json()
    assert page["steps"][0]["text"] == "Open EWL." and "answer" not in str(page).lower()


def test_test_mode_gives_no_feedback_and_guided_mode_explains(client):
    h, r = start(client, mode="test")
    ref = r.json()["ref"]
    out = act(client, h, ref, "account.channel", {"channel": "Voicemail"})
    assert set(out) == {"recorded", "effect", "completed"}  # nothing that tells the trainee they were wrong
    h, r = start(client, mode="guided")
    assert r.json()["callouts"]["4"][0].startswith("Always select")
    out = act(client, h, r.json()["ref"], "account.channel", {"channel": "Voicemail"})
    assert out["feedback"]["level"] == "warn" and out["feedback"]["expected"] == {"channel": "Internal"}
    assert out["feedback"]["kc"][0]["step"] == 10 and out["next"]["label"]


def test_full_attempt_is_scored_stored_and_visible_to_a_supervisor(client):
    sc = config.scenarios()["no_active_policy"]
    h, r = start(client, scenario="no_active_policy", mode="practice")
    ref = r.json()["ref"]
    last = None
    for action, value in perfect_events(sc):
        last = act(client, h, ref, action, value)
    assert last["completed"] and last["result"]["score"] == 100 and last["result"]["passed"]
    assert client.post(f"/api/sim/sessions/{ref}/actions", json={"action": "x.y"}, headers=h).status_code == 409
    assert client.get(f"/api/sim/sessions/{ref}/result", headers=h).json()["score"] == 100
    mine = client.get("/api/sim/sessions", headers=h).json()["sessions"]
    assert mine[0]["ref"] == ref and mine[0]["passed"] is True
    sup = headers("supervisor.demo")
    assert any(s["ref"] == ref for s in client.get("/api/sim/sessions?everyone=true", headers=sup).json()["sessions"])
    assert client.post(f"/api/sim/sessions/{ref}/actions", json={"action": "x.y"}, headers=sup).status_code in (403, 409)


def test_finishing_early_marks_the_rest_as_missed_and_other_trainees_cannot_peek(client):
    h, r = start(client, mode="test")
    ref = r.json()["ref"]
    act(client, h, ref, "ewl.open")
    result = client.post(f"/api/sim/sessions/{ref}/finish", headers=h).json()
    assert not result["passed"] and result["score"] < 20 and result["items"][-1]["status"] == "missed"
    assert client.post(f"/api/sim/sessions/{ref}/finish", headers=h).json()["score"] == result["score"]  # idempotent
    other = headers("processor.demo")
    assert client.get(f"/api/sim/sessions/{ref}", headers=other).status_code == 403
    assert client.get("/api/sim/sessions", headers=headers("trainee.demo")).status_code == 200


def test_bad_input_is_rejected(client):
    h = headers("trainee.demo")
    assert client.post("/api/sim/sessions", json={"scenario_id": "nope", "mode": "test"}, headers=h).status_code == 404
    assert client.post("/api/sim/sessions", json={"scenario_id": "clean_renewal", "mode": "easy"}, headers=h).status_code == 422
    _, r = start(client)
    ref = r.json()["ref"]
    bad = client.post(f"/api/sim/sessions/{ref}/actions", json={"action": "DROP TABLE;"}, headers=h)
    assert bad.status_code == 422


# ---- the assistant is switched off during a Test ----------------------------------------------------------

def _chat_call(client, h):
    chat = client.post("/api/chat/conversations", json={}, headers=h).json()["id"]
    return chat, client.post(f"/api/chat/conversations/{chat}/messages", json={"content": "What do I do in step 14?"}, headers=h)


def test_assistant_is_blocked_while_a_test_is_open_and_returns_when_it_ends(client):
    h, r = start(client, user="supervisor.demo", mode="test")
    ref = r.json()["ref"]
    assert r.json()["assistant_allowed"] is False
    status = client.get("/api/chat/status", headers=h).json()
    assert status["locked"] and status["test"]["ref"] == ref
    chat, blocked = _chat_call(client, h)
    assert blocked.status_code == 403 and "Test" in blocked.json()["detail"]
    assert client.post(f"/api/chat/conversations/{chat}/regenerate", headers=h).status_code == 403
    files = {"file": ("note.txt", b"hello", "text/plain")}
    assert client.post(f"/api/chat/conversations/{chat}/attachments", files=files, headers=h).status_code == 403
    # the lock belongs to the person taking the test, not to everyone
    assert client.get("/api/chat/status", headers=headers("processor.demo")).json()["locked"] is False
    client.post(f"/api/sim/sessions/{ref}/finish", headers=h)
    assert client.get("/api/chat/status", headers=h).json()["locked"] is False
    assert _chat_call(client, h)[1].status_code == 200


def test_guided_and_practice_attempts_do_not_block_the_assistant(client):
    for mode in ("guided", "practice"):
        h, r = start(client, user="supervisor.demo", mode=mode)
        assert r.json()["assistant_allowed"] is True
        assert client.get("/api/chat/status", headers=h).json()["locked"] is False
        assert _chat_call(client, h)[1].status_code == 200
        client.post(f"/api/sim/sessions/{r.json()['ref']}/finish", headers=h)


def test_an_abandoned_test_stops_blocking_after_a_while(client):
    from datetime import timedelta
    from sqlalchemy import update
    from app.db.session import SessionLocal
    from app.models import SimSession, utcnow
    h, r = start(client, user="supervisor.demo", mode="test")
    ref = r.json()["ref"]
    assert client.get("/api/chat/status", headers=h).json()["locked"]
    with SessionLocal() as db:
        db.execute(update(SimSession).where(SimSession.ref == ref).values(started_at=utcnow() - timedelta(hours=4)))
        db.commit()
    assert client.get("/api/chat/status", headers=h).json()["locked"] is False
    client.post(f"/api/sim/sessions/{ref}/finish", headers=h)
