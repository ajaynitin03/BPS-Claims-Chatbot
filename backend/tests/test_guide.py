"""The processing team's guide: step answers match the rules, checklists, flags and handover."""
import pytest

from app.services.chat import steps
from tests.conftest import headers
from tests.test_chat import ask, new_chat


def test_every_step_has_a_playbook_and_matches_the_rule_files(registry):
    assert sorted(steps.playbook()) == list(range(1, 17))
    for product in steps.PRODUCTS:
        for number in range(1, 17):
            title, body = steps.step_text(registry, number, product)
            assert title.startswith(f"Step {number}: ") and body
    auto = steps.step_text(registry, 7, "auto")[1]
    assert "vehicle registration" in auto and "Registered owner vs applicant" in auto
    assert "100,000" in steps.step_text(registry, 15, "auto")[1]
    assert "does not apply" in steps.step_text(registry, 10, "life")[1]
    assert "60,000 or less" in steps.step_text(registry, 1, "auto")[1]


@pytest.mark.parametrize("text,expected", [
    ("I have a doubt about step 7", [7]), ("what is S12?", [12]), ("explain steps 8 to 11", [8, 9, 10, 11]),
    ("step 10 or 16", [10, 16]), ("the seventh check", [7]), ("what about the 15th step", [15]),
    ("step sixteen please", [16]), ("I have 3 claims", []),
])
def test_step_numbers_are_understood(text, expected):
    assert steps.numbered_steps(text) == expected


def test_assistant_answers_step_questions_without_any_case(client):
    h = headers("processor.demo")
    chat = new_chat(client, h)
    listed = ask(client, h, chat, "What are the 16 underwriting steps I have to do?")
    source = listed["sources"][0]
    assert source["kind"] == "step" and "16. Final underwriting file readiness" in source["text"]
    one = ask(client, h, chat, "I have a doubt about step 7 for auto. What do I check?")
    assert one["sources"][0]["step"] == 7 and "vehicle registration" in one["sources"][0]["text"]
    follow = ask(client, h, chat, "what is the next step?")
    assert [s["step"] for s in follow["sources"] if s.get("step")][0] == 8
    topic = ask(client, h, new_chat(client, h), "The name on the ID does not match. What do I do?")
    assert 3 in [s.get("step") for s in topic["sources"]]


def sheet(client, h, ref, product="auto"):
    r = client.post("/api/worksheets", json={"case_ref": ref, "product_line": product}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_checklist_for_a_case_from_another_system(client):
    h, other, underwriter = headers("processor.demo"), headers("senior.demo"), headers("underwriter.demo")
    w = sheet(client, h, "ext-7781", "auto")
    assert w["case_ref"] == "EXT-7781" and w["total"] == 16 and w["next"] == 1 and not w["in_this_app"]
    url = f"/api/worksheets/{w['id']}"
    assert client.get(url, headers=other).status_code == 404  # private to its owner
    for n in (1, 2, 3):
        w = client.patch(f"{url}/steps/{n}", json={"state": "ok"}, headers=h).json()
    w = client.patch(f"{url}/steps/4", json={"state": "doubt", "note": "unsure about business use"}, headers=h).json()
    assert w["done"] == 3 and w["next"] == 4 and w["doubts"] == [4]

    chat = new_chat(client, h)
    reply = ask(client, h, chat, "What did I miss and what do I do next?", worksheet_id=w["id"])
    kinds = [s["kind"] for s in reply["sources"]]
    assert kinds[0] == "checklist" and "Next step to do: step 4" in reply["sources"][0]["text"]
    assert any(s.get("step") == 4 for s in reply["sources"])
    assert client.post(f"/api/chat/conversations/{chat}/messages", json={"content": "x", "worksheet_id": w["id"]},
                       headers=other).status_code == 404

    assert client.patch(f"{url}/steps/9", json={"state": "fast"}, headers=h).status_code == 422
    assert client.post(f"{url}/flag", json={"step": 7, "note": "SSN 123-45-6789"}, headers=h).status_code == 400
    w = client.post(f"{url}/flag", json={"step": 7, "note": "Registered to a different person"}, headers=h).json()
    assert w["risks"] == [7] and w["flags"][0]["kind"] == "risk"
    refused = client.post(f"{url}/send", json={}, headers=h)
    assert refused.status_code == 409 and "4, 5, 6, 8" in refused.json()["detail"]
    w = client.post(f"{url}/send", json={"confirm_open": True, "note": "please look"}, headers=h).json()
    note = w["flags"][-1]["note"]
    assert w["status"] == "sent" and "Registered to a different person" in note
    assert "Doubts: 4." in note and "(unsure about business use)" in note
    assert "Not checked: 5." in note

    assert client.get("/api/flags", headers=h).status_code == 403  # processors cannot read the underwriter queue
    items = [f for f in client.get("/api/flags", headers=underwriter).json()["items"] if f["case_ref"] == "EXT-7781"]
    assert {f["kind"] for f in items} == {"risk", "handover"}
    assert client.post(f"/api/flags/{items[0]['id']}/seen", headers=h).status_code == 403
    assert client.post(f"/api/flags/{items[0]['id']}/seen", headers=underwriter).json()["status"] == "seen"


def test_fast_track_needs_no_further_steps_and_life_skips_step_ten(client):
    h = headers("processor.demo")
    w = sheet(client, h, "EXT-FAST", "renters")
    w = client.patch(f"/api/worksheets/{w['id']}/steps/1", json={"state": "fast"}, headers=h).json()
    assert w["fast_track"] and w["total"] == 1 and not w["open"]
    assert client.post(f"/api/worksheets/{w['id']}/send", json={}, headers=h).status_code == 201
    life = sheet(client, h, "EXT-LIFE", "life")
    assert life["total"] == 15
    assert client.patch(f"/api/worksheets/{life['id']}/steps/10", json={"state": "ok"}, headers=h).status_code == 404
    assert client.post("/api/worksheets", json={"case_ref": "NOPRODUCT"}, headers=h).status_code == 422


@pytest.mark.parametrize("text,expected", [
    ("Car applicant has 3 claims in the last 3 years", [10, 15]), ("The lease agreement is unsigned", [12]),
    ("The name on the ID does not match", [3]), ("I think this is a duplicate", [13]), ("hello there", []),
])
def test_everyday_descriptions_lead_to_the_right_step(text, expected):
    assert steps.topic_steps(text)[:len(expected)] == expected and (expected or not steps.topic_steps(text))


def test_ordinary_answers_are_not_signed_and_instructions_are_not_cited():
    from app.services.chat.engine import tidy

    assert tidy("Refer it [1][Rules].\n\n[Your name]", "The ID does not match") == "Refer it [1]."
    assert tidy("Hi,\n\n[Your name]", "Draft an email asking for the lease").endswith("[Your name]")


def test_attention_today_is_for_the_person_asking(client):
    processor, underwriter = headers("processor.demo"), headers("underwriter.demo")
    w = sheet(client, processor, "EXT-ATTN", "auto")
    client.patch(f"/api/worksheets/{w['id']}/steps/1", json={"state": "ok"}, headers=processor)
    client.patch(f"/api/worksheets/{w['id']}/steps/2", json={"state": "doubt", "note": "unsure"}, headers=processor)

    mine = {g["key"]: g for g in client.get("/api/attention", headers=processor).json()["groups"]}
    assert {"unfinished", "overdue", "soon", "high", "new"} <= set(mine) and "flags" not in mine
    assert any(line.startswith("EXT-ATTN: 1 of 16") and "doubt at step 2" in line for line in mine["unfinished"]["lines"])
    theirs = {g["key"] for g in client.get("/api/attention", headers=underwriter).json()["groups"]}
    assert {"flags", "approvals"} <= theirs and "unfinished" not in theirs

    for question in ("What needs attention today?", mine["unfinished"]["question"], mine["overdue"]["question"]):
        reply = ask(client, processor, new_chat(client, processor), question, worksheet_id=w["id"])
        source = reply["sources"][0]
        assert source["title"] == "Needs attention today" and "EXT-ATTN" in source["text"], question
        assert not any(s.get("step") for s in reply["sources"]), question
    assert client.get("/api/chat/starters", headers=processor).json()["prompts"][0] == "What needs attention today?"
