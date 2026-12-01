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


# ---- questions the KCs cannot answer, and the answer check ------------------------------------------------

def test_uncovered_questions_are_kept_for_supervisors_and_counted_once(client):
    h = headers("trainee.demo")
    for who in ("trainee.demo", "trainee.demo"):
        chat = new_chat(client, headers(who))
        ask(client, headers(who), chat, "How do I cancel a VPP policy and refund the member?")
    chat = new_chat(client, h)
    ask(client, h, chat, "hello")  # a greeting is not a gap
    ask(client, h, chat, "What do I do in step 14?")  # answered from the KC
    sup = headers("supervisor.demo")
    everything = client.get("/api/chat/gaps", headers=sup).json()["gaps"]
    gaps = [g for g in everything if "refund" in g["question"]]
    assert len(gaps) == 1 and gaps[0]["asked"] >= 2
    assert not any(g["question"].lower().startswith(("hello", "what do i do in step")) for g in everything)
    assert client.get("/api/chat/gaps", headers=h).status_code == 403  # trainees cannot read the list
    assert client.post("/api/chat/gaps/handled", json={"key": gaps[0]["key"]}, headers=sup).json()["updated"] >= 2
    assert not any("refund" in g["question"] for g in client.get("/api/chat/gaps", headers=sup).json()["gaps"])
    assert any("refund" in g["question"] for g in client.get("/api/chat/gaps?handled=true", headers=sup).json()["gaps"])
    assert client.post("/api/chat/gaps/handled", json={"key": "nothing"}, headers=sup).status_code == 404


def test_answer_check_flags_steps_the_assistant_was_not_shown():
    from app.services.chat.gaps import unsupported_steps
    shown = [{"n": 1, "kind": "kc", "step": 14, "text": "Step 14: Click Reach Us Out. Continue to Step 15."}]
    assert unsupported_steps("Per Step 14 [1], send the letter, then go to Step 15.", shown, "what is step 14?") == []
    assert unsupported_steps("Do step 9 first, then Step 14 [1].", shown, "letter?") == [9]
    assert unsupported_steps("Steps 14 and 20 apply.", shown, "letter?") == [20]
    assert unsupported_steps("Run `step 99` in code", shown, "x") == []  # code is ignored
    assert unsupported_steps("As you asked about step 3, see step 3.", [], "tell me step 3") == []


def test_similar_wordings_of_one_question_count_as_one():
    from app.services.chat.gaps import normalize
    assert normalize("How do I cancel a VPP policy?") == normalize("how to cancel the VPP policy")
