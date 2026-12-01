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


def sheet(client, h, ref, product="auto"):
    r = client.post("/api/worksheets", json={"case_ref": ref, "product_line": product}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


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


