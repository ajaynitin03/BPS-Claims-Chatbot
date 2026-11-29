"""Assistant chat: privacy between users, streaming, lookups, attachments, stop, edit, regenerate and feedback."""
import io
import json
import threading

import pytest

from app.core.config import Settings
from app.db.session import SessionLocal
from app.models import Application, Claim
from app.services.ai.gemini import GeminiProvider, ProviderError
from app.services.ai.keys import KeyManager
from app.services.ai.service import AIService
from app.services.chat import engine
from tests.conftest import headers


def events(response) -> list[tuple[str, dict]]:
    out = []
    for block in response.text.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if "event" in lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


def new_chat(client, h, **body) -> int:
    r = client.post("/api/chat/conversations", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def ask(client, h, chat, content, **extra) -> dict:
    r = client.post(f"/api/chat/conversations/{chat}/messages", json={"content": content, **extra}, headers=h)
    assert r.status_code == 200, r.text
    got = events(r)
    assert got[0][0] == "start" and got[-1][0] == "done", [e for e, _ in got]
    streamed = "".join(d["text"] for e, d in got if e == "delta")
    return {**got[-1][1]["message"], "streamed": streamed, "events": got}


def case_numbers(status="AWAITING_EVIDENCE"):
    with SessionLocal() as db:
        app = db.query(Application).filter(Application.status == status).order_by(Application.id).first()
        claim = db.query(Claim).order_by(Claim.id).first()
        return app.application_number, app.applicant.full_name, claim.claim_number


class FakeStream:
    """Stands in for GeminiProvider.stream and records what would have been sent."""

    def __init__(self, pieces=("Hello ", "there [1] [9].")):
        self.pieces, self.sent = pieces, []
        self.gate: threading.Event | None = None

    def stream(self, system, turns, info, **kw):
        self.sent.append({"system": system, "turns": turns, **kw})
        info["model"] = "fake-model"
        for i, piece in enumerate(self.pieces):
            if i == 1 and self.gate:
                self.gate.wait(10)
            if isinstance(piece, Exception):
                raise piece
            yield piece


@pytest.fixture
def gemini(monkeypatch):
    fake = FakeStream()
    ai = AIService(Settings(_env_file=None, ai_provider="auto"), provider=fake,
                   keys=KeyManager([("key1", "k", "p")], rpm_limit=100))
    monkeypatch.setattr(engine, "get_ai_service", lambda: ai)
    return fake


def test_chats_are_private_to_their_owner(client):
    mine, theirs = headers("underwriter.demo"), headers("processor.demo")
    chat = new_chat(client, mine)
    reply = ask(client, mine, chat, "hello")
    assert client.get(f"/api/chat/conversations/{chat}", headers=theirs).status_code == 404
    assert client.delete(f"/api/chat/conversations/{chat}", headers=theirs).status_code == 404
    assert client.patch(f"/api/chat/messages/{reply['id']}", json={"feedback": "up"}, headers=theirs).status_code == 404
    assert client.post(f"/api/chat/messages/{reply['id']}/stop", headers=theirs).status_code == 404
    assert chat not in [c["id"] for c in client.get("/api/chat/conversations", headers=theirs).json()["items"]]
    assert client.get("/api/chat/conversations", headers={}).status_code == 401


def test_offline_mode_looks_up_a_named_case_and_cites_it(client):
    h = headers("underwriter.demo")
    number, applicant, _ = case_numbers()
    chat = new_chat(client, h)
    reply = ask(client, h, chat, f"What is missing on {number}?")
    assert reply["provider"] == "local" and reply["status"] == "complete" and reply["streamed"]
    assert {s["case_ref"] for s in reply["sources"] if s["kind"] == "case"} == {number}
    assert any(s["cited"] for s in reply["sources"]) and "[1]" in reply["content"]
    follow = ask(client, h, chat, "why is it referred?")  # "it" means the case already being discussed
    assert any(s.get("case_ref") == number for s in follow["sources"])
    by_name = ask(client, h, new_chat(client, h), f"Show me the file for {applicant}")
    assert any(s.get("case_ref") == number for s in by_name["sources"])
    title = client.get(f"/api/chat/conversations/{chat}", headers=h).json()["title"]
    assert title == f"What is missing on {number}?"


def test_lists_overview_and_knowledge_lookups(client):
    h = headers("underwriter.demo")
    listed = ask(client, h, new_chat(client, h), "Which applications are awaiting evidence?")
    assert listed["sources"][0]["kind"] == "lookup" and "APP-" in listed["sources"][0]["text"]
    overview = ask(client, h, new_chat(client, h), "What needs attention today?")
    assert "Applications by status" in overview["sources"][0]["text"]
    knowledge = ask(client, h, new_chat(client, h), "What documents are needed for a water damage claim?")
    assert any(s["kind"] == "knowledge" for s in knowledge["sources"])
    nothing = ask(client, h, new_chat(client, h), "Who won the football last night?")
    assert not nothing["sources"] and "offline mode" in nothing["content"]


def test_gemini_reply_streams_keeps_history_and_drops_bad_citations(client, gemini):
    h = headers("underwriter.demo")
    chat = new_chat(client, h)
    number, _, _ = case_numbers()
    reply = ask(client, h, chat, f"Tell me about {number}. My email is jo@example.com")
    assert reply["provider"] == "gemini" and reply["model"] == "fake-model"
    assert reply["content"] == "Hello there [1] ." and reply["streamed"] == "Hello there [1] [9]."
    sent = gemini.sent[0]
    flat = json.dumps(sent["turns"])
    assert "jo@example.com" not in flat and "[EMAIL]" in flat and "<<<SOURCE id=1>>>" in flat
    assert sent["max_calls"] == 2
    ask(client, h, chat, "and what next?")
    roles = [role for role, _ in gemini.sent[1]["turns"]]
    assert roles == ["user", "model", "user"]


def test_failure_falls_back_offline_and_says_why(client, gemini):
    gemini.pieces = (ProviderError("Gemini request failed after retries."),)
    h = headers("underwriter.demo")
    reply = ask(client, h, new_chat(client, h), "What needs attention today?")
    assert reply["provider"] == "local" and "offline answer" in reply["notice"] and reply["content"]


def test_stop_keeps_the_partial_reply(client, gemini):
    h = headers("underwriter.demo")
    chat = new_chat(client, h)
    gemini.pieces = ("First part. ", "Second part.")
    gemini.gate = threading.Event()

    def press_stop():
        for _ in range(200):
            if engine.ACTIVE:
                message_id, signal = next(iter(engine.ACTIVE.items()))
                if gemini.sent:
                    signal.set()
                    break
            threading.Event().wait(0.02)
        gemini.gate.set()

    stopper = threading.Thread(target=press_stop)
    stopper.start()
    reply = ask(client, h, chat, "write something long")
    stopper.join()
    assert reply["status"] == "stopped" and reply["content"] == "First part. "


def test_edit_resend_and_regenerate_replace_later_messages(client):
    h = headers("underwriter.demo")
    chat = new_chat(client, h)
    first = ask(client, h, chat, "hello")
    ask(client, h, chat, "thanks")
    user_id = first["events"][0][1]["user_message"]["id"]
    ask(client, h, chat, "What needs attention today?", edit_message_id=user_id)
    messages = client.get(f"/api/chat/conversations/{chat}", headers=h).json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"] and "attention" in messages[0]["content"]
    client.patch(f"/api/chat/messages/{messages[1]['id']}", json={"feedback": "up"}, headers=h)
    r = client.post(f"/api/chat/conversations/{chat}/regenerate", headers=h)
    assert events(r)[-1][0] == "done"
    after = client.get(f"/api/chat/conversations/{chat}", headers=h).json()["messages"]
    assert len(after) == 2 and after[1]["feedback"] is None  # a new reply, not the rated one


def test_attachments_are_read_screened_and_used(client, gemini):
    h = headers("underwriter.demo")
    chat = new_chat(client, h)
    url = f"/api/chat/conversations/{chat}/attachments"
    note = ("note.txt", b"Policy holder: Demo Person\nExcess: 250 demo dollars", "text/plain")
    assert client.post(url, files={"file": note}, headers=h).status_code == 400  # not attested synthetic
    assert client.post(url, files={"file": ("x.exe", b"MZ", "application/octet-stream")},
                       data={"synthetic_attestation": "true"}, headers=h).status_code == 400
    assert client.post(url, files={"file": ("r.txt", b"SSN: 123-45-6789", "text/plain")},
                       data={"synthetic_attestation": "true"}, headers=h).status_code == 400
    ok = client.post(url, files={"file": note}, data={"synthetic_attestation": "true"}, headers=h)
    assert ok.status_code == 201 and ok.json()["kind"] == "text"
    reply = ask(client, h, chat, "What is the excess?", attachment_ids=[ok.json()["id"]])
    assert reply["sources"][0]["kind"] == "attachment" and "250" in reply["sources"][0]["text"]
    other = new_chat(client, h)
    assert client.post(f"/api/chat/conversations/{other}/messages",
                       json={"content": "x", "attachment_ids": [ok.json()["id"]]}, headers=h).status_code == 404


def test_pictures_are_reencoded_sent_to_the_model_and_private(client, gemini):
    from PIL import Image

    h = headers("underwriter.demo")
    chat = new_chat(client, h)
    buf = io.BytesIO()
    Image.new("RGB", (3000, 900), "white").save(buf, "PNG")
    r = client.post(f"/api/chat/conversations/{chat}/attachments",
                    files={"file": ("photo.png", buf.getvalue(), "image/png")},
                    data={"synthetic_attestation": "true"}, headers=h)
    assert r.status_code == 201, r.text
    image = client.get(f"/api/chat/attachments/{r.json()['id']}/image", headers=h)
    assert image.status_code == 200 and max(Image.open(io.BytesIO(image.content)).size) == 1600
    assert client.get(f"/api/chat/attachments/{r.json()['id']}/image",
                      headers=headers("processor.demo")).status_code == 404
    ask(client, h, chat, "What is in this picture?", attachment_ids=[r.json()["id"]])
    parts = gemini.sent[0]["turns"][-1][1]
    assert any(isinstance(p, tuple) and p[1] == "image/png" for p in parts)
    assert client.delete(f"/api/chat/conversations/{chat}", headers=h).status_code == 200
    assert client.get(f"/api/chat/attachments/{r.json()['id']}/image", headers=h).status_code == 404


def test_evidence_request_is_only_proposed_until_confirmed(client):
    h = headers("underwriter.demo")
    number, _, _ = case_numbers()
    chat = new_chat(client, h, case_ref=number)
    before = client.get(f"/api/applications/{number}", headers=h).json()
    reply = ask(client, h, chat, "Draft an email requesting the missing documents")
    assert reply["action"]["type"] == "request_evidence" and reply["action"]["application_number"] == number
    assert reply["action"]["items"]
    after = client.get(f"/api/applications/{number}", headers=h).json()
    assert len(after["evidence_requests"]) == len(before["evidence_requests"])  # asking changed nothing
    done = client.patch(f"/api/chat/messages/{reply['id']}", json={"action_done": True}, headers=h)
    assert done.json()["action"]["done"] is True and done.json()["feedback"] is None
    rated = client.patch(f"/api/chat/messages/{reply['id']}", json={"feedback": "down"}, headers=h)
    assert rated.json()["feedback"] == "down"


def test_search_pin_rename_and_unknown_case(client):
    h = headers("senior.demo")
    chat = new_chat(client, h)
    ask(client, h, chat, "zebra crossing question")
    found = client.get("/api/chat/conversations", params={"q": "zebra"}, headers=h).json()["items"]
    assert [c["id"] for c in found] == [chat]
    r = client.patch(f"/api/chat/conversations/{chat}", json={"title": "Renamed", "pinned": True}, headers=h)
    assert r.json()["title"] == "Renamed" and r.json()["pinned"] is True
    assert client.post("/api/chat/conversations", json={"case_ref": "APP-9999-0000"}, headers=h).status_code == 404
    assert client.get("/api/chat/starters", headers=h).json()["prompts"]


def test_an_unrelated_question_does_not_drag_the_previous_case_along(client):
    h = headers("underwriter.demo")
    number, _, _ = case_numbers()
    chat = new_chat(client, h)
    ask(client, h, chat, f"What is missing on {number}?")
    for unrelated in ("Show a table comparing actual cash value and replacement cost",
                      "Write a haiku about this autumn weather"):
        reply = ask(client, h, chat, unrelated)
        assert not any(s.get("case_ref") for s in reply["sources"]), unrelated
    ask(client, h, chat, f"Back to {number}")
    for related in ("and what is still missing?", "Draft a short email to them", "Summarise the application"):
        assert any(s.get("case_ref") == number for s in ask(client, h, chat, related)["sources"]), related
    text = ask(client, h, chat, "why?")["sources"][0]["text"]
    assert "{" not in text and "_" not in text.replace("APP_", "")


def test_every_case_number_in_the_database_is_recognised(client):
    """Regression: demo cases such as APP-DEMO-03 were never recognised."""
    from app.services.chat.context import find_refs

    with SessionLocal() as db:
        numbers = [a.application_number for a in db.query(Application)] + [c.claim_number for c in db.query(Claim)]
        assert any("-DEMO-" in n for n in numbers)
        for number in numbers:
            assert number in find_refs(db, f"What is missing on {number}?"), number
            assert number in find_refs(db, f"please check {number.lower()}, thanks"), number


@pytest.mark.parametrize("shown", ["Here", "1. Fast-track gate\n2. Completeness\n" * 12])
def test_a_cut_off_reply_is_never_left_half_written(client, gemini, shown):
    h = headers("underwriter.demo")
    real, attempts = gemini.stream, []

    def flaky(*args, **kwargs):
        attempts.append((kwargs["max_calls"], kwargs["whole"]))
        gemini.pieces = (shown, ProviderError("cut")) if len(attempts) == 1 else ("A complete answer.",)
        return real(*args, **kwargs)

    gemini.stream = flaky
    reply = ask(client, h, new_chat(client, h), "What are the 16 steps?")
    assert reply["content"] == "A complete answer." and reply["provider"] == "gemini" and not reply["notice"]
    assert attempts == [(2, False), (1, True)] and any(e == "reset" for e, _ in reply["events"])

    def broken(*args, **kwargs):
        gemini.pieces = (ProviderError("busy"),) if kwargs["whole"] else (shown, ProviderError("cut"))
        return real(*args, **kwargs)

    gemini.stream = broken
    failed = ask(client, h, new_chat(client, h), "What are the 16 steps?")
    assert failed["provider"] == "local" and "16. Final underwriting file readiness" in failed["content"]
    assert "offline answer" in failed["notice"]
