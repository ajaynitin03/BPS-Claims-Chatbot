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
    assert any(h.startswith("Conversant") and "Internal" in t for h, t in chunks.items())
    assert not any("Screen " in h or "Screen " in t for h, t in chunks.items())  # people do not know screen numbers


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

def start(client, user="trainee.demo", scenario="clean_renewal", mode="test", seed=0):
    """seed 0 is the standard data, so tests can answer from the answer key. Real attempts get their own seed."""
    h = headers(user)
    r = client.post("/api/sim/sessions", json={"scenario_id": scenario, "mode": mode, "seed": seed}, headers=h)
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
    assert len(listed["scenarios"]) == 10 and listed["modes"] == ["guided", "practice", "test"]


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


# ---- every attempt gets its own data ----------------------------------------------------------------------

SEEDS = (1, 7, 424242, 1999999999)


@pytest.mark.parametrize("sid", list(config.scenarios()))
@pytest.mark.parametrize("seed", SEEDS)
def test_a_perfect_run_passes_with_any_seed(sid, seed):
    sc = config.scenario_for(sid, seed)
    result = run(sc, perfect_events(sc))
    assert result["score"] == 100 and result["passed"] and not result["critical_failed"]


def test_the_same_seed_gives_the_same_case_and_a_new_seed_gives_a_new_one():
    a, b, c = (config.scenario_for("clean_renewal", s) for s in (11, 11, 12))
    assert a.public == b.public and a.hidden == b.hidden
    assert a.public["member"]["number"] != c.public["member"]["number"]
    assert a.public["member"]["number"] != config.scenarios()["clean_renewal"].public["member"]["number"]
    assert config.scenario_for("clean_renewal", 0).public == config.scenarios()["clean_renewal"].public


def test_data_stays_consistent_inside_one_attempt():
    sc = config.scenario_for("member_number_mismatch", 99)
    member, doc = sc.public["member"]["number"], sc.public["document"]["member_no"]
    assert doc != member and sorted(doc) == sorted(member)  # one pair of digits swapped
    assert sc.hidden["rescan"]["document_member_no"] == member
    assert all(p["policy_ref"] == member for p in sc.public["products"])
    assert sc.public["addresses"]["policy"] == sc.public["addresses"]["mailing"] == sc.public["addresses"]["physical"]
    assert sc.hidden["iso"]["fire_department"].startswith(sc.public["addresses"]["policy"]["city"])
    mism = config.scenario_for("address_mismatch", 99).public["addresses"]
    assert mism["physical"]["line1"] != mism["policy"]["line1"] and mism["physical"]["zip"] != mism["policy"]["zip"]


def test_worklist_has_lookalike_rows_and_one_right_answer():
    sc = config.scenario_for("clean_renewal", 5)
    case = sc.hidden["case_no"]
    rows = sc.public["worklist"]["rows"]
    mine = [r for r in rows if r["case_no"] == case]
    assert len(mine) == 1 and mine[0]["assigned_to"] == "__ME__"
    near = [r for r in rows if r["case_no"] != case and sum(a != b for a, b in zip(r["case_no"], case)) <= 2]
    assert len(near) >= 3  # other cases that look almost the same
    assert len({r["case_no"] for r in rows}) == len(rows)


def test_new_attempts_draw_new_data_and_remember_the_seed(client):
    h = headers("trainee.demo")
    a = client.post("/api/sim/sessions", json={"scenario_id": "clean_renewal", "mode": "practice"}, headers=h).json()
    b = client.post("/api/sim/sessions", json={"scenario_id": "clean_renewal", "mode": "practice"}, headers=h).json()
    assert a["public"]["member"]["number"] != b["public"]["member"]["number"]
    again = client.get(f"/api/sim/sessions/{a['ref']}", headers=h).json()
    assert again["public"]["member"]["number"] == a["public"]["member"]["number"]  # a reload shows the same case
    from app.db.session import SessionLocal
    from app.models import SimSession
    with SessionLocal() as db:
        row = db.query(SimSession).filter_by(ref=a["ref"]).one()
        assert row.seed > 0 and row.kc_version == kclib.get(KC_ID).version


def test_mixed_cases_need_both_decisions():
    sc = config.scenarios()["mixed_member_and_address"]
    ids = [i.id for i in sc.items]
    assert "rescan" in ids and "letter" in ids and ids[-1] == "take_action"
    sc = config.scenarios()["mixed_member_and_error"]
    assert "rescan" in [i.id for i in sc.items] and sc.items[-1].action == "worklist.pend"


# ---- progress, drills, replay, assignments and the supervisor dashboard -----------------------------------------

def play(client, user="trainee.demo", scenario="no_active_policy", mode="practice", perfect=True, seed=0):
    h, r = start(client, user=user, scenario=scenario, mode=mode, seed=seed)
    ref = r.json()["ref"]
    if perfect:
        for action, value in perfect_events(config.scenarios()[scenario]):
            act(client, h, ref, action, value)
    else:
        act(client, h, ref, "ewl.open")
        client.post(f"/api/sim/sessions/{ref}/finish", headers=h)
    return h, ref


def test_learning_path_moves_from_guided_to_practice_to_test(client):
    h = headers("trainee.demo")
    before = {p["scenario_id"]: p for p in client.get("/api/sim/progress", headers=h).json()["scenarios"]}
    play(client, scenario="no_active_policy", mode="guided")
    after = client.get("/api/sim/progress", headers=h).json()
    row = next(p for p in after["scenarios"] if p["scenario_id"] == "no_active_policy")
    assert row["stages"]["guided"]["passed"] and row["next"] in ("practice", "test", None)  # never back to guided
    assert after["total"] == 10 and after["ready"] is False
    assert before["no_active_policy"]["stages"]["guided"]["attempts"] <= row["stages"]["guided"]["attempts"] - 1


def test_replay_lists_every_action_and_what_was_expected(client):
    h, ref = play(client, scenario="no_active_policy", mode="practice", perfect=False)
    r = client.get(f"/api/sim/sessions/{ref}/replay", headers=h).json()
    assert r["timeline"][0]["action"] == "ewl.open" and r["timeline"][0]["status"] == "correct"
    assert r["missed"] and r["missed"][0]["kc"]
    h2, r2 = start(client, scenario="no_active_policy")
    assert client.get(f"/api/sim/sessions/{r2.json()['ref']}/replay", headers=h2).status_code == 409  # still running


def test_retry_gives_the_same_case_again(client):
    h, r = start(client, scenario="clean_renewal", mode="practice", seed=None)
    ref = r.json()["ref"]
    first = r.json()["public"]["member"]["number"]
    assert client.post(f"/api/sim/sessions/{ref}/retry", json={}, headers=h).status_code == 409  # not finished yet
    client.post(f"/api/sim/sessions/{ref}/finish", headers=h)
    again = client.post(f"/api/sim/sessions/{ref}/retry", json={"mode": "guided"}, headers=h).json()
    assert again["ref"] != ref and again["mode"] == "guided" and again["public"]["member"]["number"] == first
    assert client.post(f"/api/sim/sessions/{ref}/retry", json={}, headers=headers("supervisor.demo")).status_code == 403


def test_drills_never_send_the_answer_and_mark_choices(client):
    h = headers("trainee.demo")
    got = client.get("/api/sim/drills?count=6", headers=h).json()["questions"]
    assert 1 <= len(got) <= 6
    for q in got:
        assert "answer" not in q and "explanation" not in q and len(q["options"]) >= 2
    q = got[0]
    marks = [client.post("/api/sim/drills/answer", json={"id": q["id"], "choice": i}, headers=h).json()
             for i in range(len(q["options"]))]
    assert sum(m["correct"] for m in marks) == 1 and marks[0]["explanation"].startswith("Step ")
    assert client.post("/api/sim/drills/answer", json={"id": "nope", "choice": 0}, headers=h).status_code == 404
    assert client.get("/api/sim/drills", headers=headers("processor.demo")).status_code == 403


def test_dashboard_for_supervisors_only_with_missed_steps_and_csv(client):
    h, r = start(client, scenario="no_active_policy", mode="test")
    act(client, h, r.json()["ref"], "worklist.open")  # skips "Open EWL"
    client.post(f"/api/sim/sessions/{r.json()['ref']}/finish", headers=h)
    play(client, scenario="no_active_policy", mode="practice")
    assert client.get("/api/sim/dashboard", headers=headers("trainee.demo")).status_code == 403
    sup = headers("supervisor.demo")
    d = client.get("/api/sim/dashboard", headers=sup).json()
    row = next(s for s in d["scenarios"] if s["scenario_id"] == "no_active_policy")
    assert row["attempts"] >= 2 and row["pass_rate"] is not None and row["target_minutes"] == 5
    assert d["missed_steps"] and d["missed_steps"][0]["missed"] >= 1
    assert any(t["username"] == "trainee.demo" and t["attempts"] >= 2 for t in d["trainees"])
    csv_text = client.get("/api/sim/dashboard.csv", headers=sup)
    assert csv_text.headers["content-type"].startswith("text/csv") and "trainee.demo" in csv_text.text
    assert client.get("/api/sim/dashboard.csv", headers=headers("trainee.demo")).status_code == 403


def test_csv_cells_cannot_run_as_spreadsheet_formulas():
    from app.services.simulator.insights import _csv_safe
    assert _csv_safe("=HYPERLINK(1)") == "'=HYPERLINK(1)" and _csv_safe("+1") == "'+1" and _csv_safe("Ana") == "Ana"


def test_assignments_reach_the_trainee_and_complete_when_they_finish(client):
    sup, h = headers("supervisor.demo"), headers("trainee.demo")
    body = {"usernames": ["trainee.demo"], "scenario_id": "address_mismatch", "mode": "practice", "due_date": "2999-01-01"}
    assert client.post("/api/sim/assignments", json=body, headers=h).status_code == 403
    assert client.post("/api/sim/assignments", json={**body, "usernames": ["nobody"]}, headers=sup).status_code == 404
    assert client.post("/api/sim/assignments", json={**body, "scenario_id": "nope"}, headers=sup).status_code == 404
    made = client.post("/api/sim/assignments", json=body, headers=sup).json()["assignments"][0]
    mine = client.get("/api/sim/progress", headers=h).json()["assignments"]
    mine = next(a for a in mine if a["id"] == made["id"])
    assert not mine["done"] and not mine["overdue"] and mine["title"]
    play(client, scenario="address_mismatch", mode="practice")
    mine = client.get("/api/sim/progress", headers=h).json()["assignments"]
    assert next(a for a in mine if a["id"] == made["id"])["done"]
    assert client.delete(f"/api/sim/assignments/{made['id']}", headers=sup).status_code == 204
    assert client.delete(f"/api/sim/assignments/{made['id']}", headers=sup).status_code == 404


def test_one_slip_inside_a_critical_step_costs_points_but_does_not_fail_the_attempt():
    sc = config.scenarios()["clean_renewal"]
    events = perfect_events(sc)
    for i, (action, value) in enumerate(events):
        if action == "ewl.search" or not isinstance(value, dict):
            continue
    item = next(i for i in sc.items if i.critical and len(i.expect) >= 3)
    wrong = []
    for action, value in events:
        if action == item.action and isinstance(value, dict):
            value = dict(value)
            first = next(iter(item.expect))
            value[first] = "totally wrong"
        wrong.append((action, value))
    r = run(sc, wrong)
    assert item.id in r["critical_weak"] and not r["critical_failed"]
    assert r["score"] >= 80 and r["passed"]
