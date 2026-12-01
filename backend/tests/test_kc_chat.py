"""The assistant answers from the Knowledge Center only: step-aware sources, follow-ups, and an honest "not covered"."""
import pytest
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


# (question in a trainee's own words, the KC step that must be among the top results)
RETRIEVAL_SET = [
    ("The member number on the document is different from the account", 7),
    ("how do I check if there is an active policy to renew", 8),
    ("what if the addresses do not match", None),
    ("what do I do when the system pauses with an error during renewal", 16),
    ("I got an error when I clicked next on the rating screen", None),
    ("how do I close the work item at the end", None),
    ("when do I send the reach us out letter", None),
    ("which rating factors do I update", 15),
]


def test_retrieval_finds_the_right_kc_passage(client):
    from app.core.config import get_settings
    from app.db.session import SessionLocal
    from app.services.knowledge.retriever import FTSRetriever

    search = FTSRetriever(get_settings().index_path)
    found = 0
    with SessionLocal() as db:
        for question, step in RETRIEVAL_SET:
            hits = search.search(db, question, doc_types=["kc"], top_k=5, gate="broad")
            assert all(h.doc_id == KC for h in hits), question  # placeholders are never served
            if hits and (step is None or any(h.heading == f"Step {step}" for h in hits)):
                found += 1
    assert found >= len(RETRIEVAL_SET) - 1, f"only {found} of {len(RETRIEVAL_SET)} questions found their passage"


@pytest.mark.parametrize("question", ["Who won the football last night?", "What is the capital of France?",
                                      "Explain how to bake sourdough bread"])
def test_off_topic_questions_find_nothing(client, question):
    from app.core.config import get_settings
    from app.db.session import SessionLocal
    from app.services.knowledge.retriever import FTSRetriever

    with SessionLocal() as db:
        assert not FTSRetriever(get_settings().index_path).search(db, question, doc_types=["kc"], gate="strict")
