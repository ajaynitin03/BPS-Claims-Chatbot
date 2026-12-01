"""The assistant answers from the Knowledge Center only: step-aware sources, follow-ups, and an honest "not covered"."""
from tests.conftest import headers
from tests.test_chat import ask, new_chat

KC = "KC-VPP-NAR-001"


def sources(reply):
    return [s for s in reply["sources"] if s["kind"] == "kc"]


def test_named_step_is_answered_from_that_step(client):
    h = headers("trainee.demo")
    chat = new_chat(client, h)
    reply = ask(client, h, chat, "What do I do in step 14?")
    got = sources(reply)
    assert [s["step"] for s in got] == [14] and got[0]["kc_id"] == KC
    assert "Step 14" in reply["content"] or "step 14" in reply["content"].lower()


def test_step_range_and_kc_id(client):
    h = headers("trainee.demo")
    chat = new_chat(client, h)
    reply = ask(client, h, chat, f"Explain steps 5 to 7 of {KC}")
    assert [s["step"] for s in sources(reply)] == [5, 6, 7]


def test_follow_up_next_moves_to_the_following_step(client):
    h = headers("trainee.demo")
    chat = new_chat(client, h)
    ask(client, h, chat, "Tell me step 3")
    reply = ask(client, h, chat, "and what is next?")
    assert [s["step"] for s in sources(reply)] == [4]


def test_topic_question_finds_the_right_step(client):
    h = headers("trainee.demo")
    chat = new_chat(client, h)
    reply = ask(client, h, chat, "What do I do if the Member Number in the document does not match the account?")
    assert sources(reply) and sources(reply)[0]["kc_id"] == KC
    assert any("Member Number" in s["text"] for s in sources(reply))


def test_uncovered_question_is_not_answered_from_a_placeholder(client):
    h = headers("trainee.demo")
    chat = new_chat(client, h)
    reply = ask(client, h, chat, "How do I cancel a VPP policy and refund the member?")
    assert not any(s["kc_id"] in ("KC-VPP-CAN-004", "KC-VPP-END-002", "KC-AO-NAR-003") for s in sources(reply))
    assert "isn't covered" in reply["content"].lower() or "not covered" in reply["content"].lower()


def test_unknown_step_number_has_no_source(client):
    h = headers("trainee.demo")
    chat = new_chat(client, h)
    reply = ask(client, h, chat, "Explain step 99")
    assert not [s for s in sources(reply) if s.get("step") == 99]
