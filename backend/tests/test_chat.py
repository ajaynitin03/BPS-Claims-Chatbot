"""Assistant chat: privacy between users, streaming, lookups, attachments, stop, edit, regenerate and feedback."""
import io
import json
import threading

import pytest

from app.core.config import Settings
from app.services.ai.gemini import ProviderError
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


def test_gemini_reply_streams_keeps_history_and_drops_bad_citations(client, gemini):
    h = headers("underwriter.demo")
    chat = new_chat(client, h)
    reply = ask(client, h, chat, "Tell me about step 5. My email is jo@example.com")
    assert reply["provider"] == "gemini" and reply["model"] == "fake-model"
    assert reply["content"] == "Hello there [1] ." and reply["streamed"] == "Hello there [1] [9]."
    sent = gemini.sent[0]
    flat = json.dumps(sent["turns"])
    assert "jo@example.com" not in flat and "[EMAIL]" in flat and "<<<SOURCE id=1>>>" in flat
    assert sent["max_calls"] == 2
    ask(client, h, chat, "and what is next?")
    roles = [role for role, _ in gemini.sent[1]["turns"]]
    assert roles == ["user", "model", "user"]


def test_failure_falls_back_offline_and_says_why(client, gemini):
    gemini.pieces = (ProviderError("Gemini request failed after retries."),)
    h = headers("underwriter.demo")
    reply = ask(client, h, new_chat(client, h), "What do I do if the Member Number does not match?")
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
    reply = ask(client, h, chat, "how do I open a member account, write a long email to the member about the renewal")
    stopper.join()
    assert reply["status"] == "stopped" and reply["content"] == "First part. "


def test_edit_resend_and_regenerate_replace_later_messages(client):
    h = headers("underwriter.demo")
    chat = new_chat(client, h)
    first = ask(client, h, chat, "hello")
    ask(client, h, chat, "thanks")
    user_id = first["events"][0][1]["user_message"]["id"]
    ask(client, h, chat, "What do I do if the Member Number does not match?", edit_message_id=user_id)
    messages = client.get(f"/api/chat/conversations/{chat}", headers=h).json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"] and "Member Number" in messages[0]["content"]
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


def test_search_pin_rename_and_unknown_case(client):
    h = headers("senior.demo")
    chat = new_chat(client, h)
    ask(client, h, chat, "zebra crossing question")
    found = client.get("/api/chat/conversations", params={"q": "zebra"}, headers=h).json()["items"]
    assert [c["id"] for c in found] == [chat]
    r = client.patch(f"/api/chat/conversations/{chat}", json={"title": "Renamed", "pinned": True}, headers=h)
    assert r.json()["title"] == "Renamed" and r.json()["pinned"] is True
    assert client.post("/api/chat/conversations", json={"case_ref": "APP-9999-0000"}, headers=h).status_code == 422
    assert client.get("/api/chat/starters", headers=h).json()["prompts"]


@pytest.mark.parametrize("shown", ["Here", "1. Open EWL\n2. Open the worklist\n" * 12])
def test_a_cut_off_reply_is_never_left_half_written(client, gemini, shown):
    h = headers("underwriter.demo")
    real, attempts = gemini.stream, []

    def flaky(*args, **kwargs):
        attempts.append((kwargs["max_calls"], kwargs["whole"]))
        gemini.pieces = (shown, ProviderError("cut")) if len(attempts) == 1 else ("A complete answer.",)
        return real(*args, **kwargs)

    gemini.stream = flaky
    reply = ask(client, h, new_chat(client, h), "What do I do in step 14?")
    assert reply["content"] == "A complete answer." and reply["provider"] == "gemini" and not reply["notice"]
    assert attempts == [(2, False), (1, True)] and any(e == "reset" for e, _ in reply["events"])

    def broken(*args, **kwargs):
        gemini.pieces = (ProviderError("busy"),) if kwargs["whole"] else (shown, ProviderError("cut"))
        return real(*args, **kwargs)

    gemini.stream = broken
    failed = ask(client, h, new_chat(client, h), "What do I do in step 14?")
    assert failed["provider"] == "local" and "Step 14" in failed["content"]
    assert "offline answer" in failed["notice"]


# ---- follow-ups and feedback -------------------------------------------------------------------------

def test_follow_ups_never_mention_step_numbers(client):
    h = headers()
    chat = new_chat(client, h)
    for question in ("what is the capital of France", "what happens if the claim amount is over the limit"):
        got = ask(client, h, chat, question)
        assert got["suggestions"], question
        assert not any(__import__("re").search(r"(?i)\b(step|screen)\s*\d", s) for s in got["suggestions"]), got["suggestions"]


def test_thumbs_down_is_audited_with_its_reason_and_a_redacted_note(client):
    h, boss = headers(), headers("supervisor.demo")
    chat = new_chat(client, h)
    reply = ask(client, h, chat, "How do I open a member account?")
    note = "wrong page, call me on 555-123-4567 or mail jo@example.com"
    r = client.patch(f"/api/chat/messages/{reply['id']}", headers=h, json={"feedback": "down", "reason": "wrong", "note": note})
    assert r.status_code == 200 and r.json()["feedback"] == "down"
    rows = [x for x in client.get("/api/audit?limit=100", headers=boss).json()["items"] if x["action"] == "CHAT_FEEDBACK" and x["entity_ref"] == str(reply["id"])]
    assert len(rows) == 1
    state = rows[0]["new_state"]
    assert state["rating"] == "down" and state["reason"] == "wrong"
    assert "jo@example.com" not in json.dumps(state) and "555-123-4567" not in json.dumps(state)
    # saying the same thing again is not a new event; taking it back is
    client.patch(f"/api/chat/messages/{reply['id']}", headers=h, json={"feedback": "down", "reason": "wrong"})
    client.patch(f"/api/chat/messages/{reply['id']}", headers=h, json={"feedback": None})
    rows = [x for x in client.get("/api/audit?limit=100", headers=boss).json()["items"] if x["action"] == "CHAT_FEEDBACK" and x["entity_ref"] == str(reply["id"])]
    assert sorted(str(x["new_state"]["rating"]) for x in rows) == ["None", "down"]
    assert client.get("/api/audit/verify", headers=boss).json()["intact"] is True


def test_feedback_reason_must_be_one_of_the_known_ones_and_replies_only(client):
    h = headers()
    chat = new_chat(client, h)
    reply = ask(client, h, chat, "How do I open a member account?")
    assert client.patch(f"/api/chat/messages/{reply['id']}", headers=h, json={"feedback": "down", "reason": "rude"}).status_code == 422
    assert client.patch(f"/api/chat/messages/{reply['id']}", headers=h, json={"feedback": "down", "note": "x" * 301}).status_code == 422
    assert client.patch(f"/api/chat/messages/{reply['id']}", headers=headers("underwriter.demo"), json={"feedback": "up"}).status_code in (403, 404)
