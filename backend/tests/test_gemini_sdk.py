"""Exercises the REAL google-genai SDK against a local stand-in server (no Google calls, no real keys).

This checks that our request shape is accepted by the SDK and that real SDK exception objects are classified
correctly. It does NOT prove Google's service accepts the request; that needs a live key.
"""
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.core.config import Settings
from app.db.session import SessionLocal
from app.services.ai.gemini import GeminiProvider, ProviderError, _default_client_factory
from app.services.ai.keys import AllCredentialsUnavailable, KeyManager
from app.services.ai.service import AIService
from pydantic import BaseModel


class AnswerOut(BaseModel):
    answer: str
    citations: list[str]
    inferences: list[str]
    insufficient: bool


class SummaryOut(BaseModel):
    headline: str
    key_facts: list[str]
    attention_items: list[str]
    suggested_next_steps: list[str]


class FieldOut(BaseModel):
    name: str
    value: str
    evidence_quote: str


class ExtractionOut(BaseModel):
    document_type: str
    fields: list[FieldOut]


class Fake(BaseHTTPRequestHandler):
    script: list = []
    requests: list = []

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.requests.append({"path": self.path, "key": self.headers.get("x-goog-api-key"), "body": body})
        status, payload = Fake.script.pop(0)
        if status == 200 and "streamGenerateContent" in self.path:  # server-sent events, one per chunk
            data = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in payload).encode()
            kind = "text/event-stream"
        else:
            data, kind = json.dumps(payload).encode(), "application/json"
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802  (model listing)
        data = json.dumps({"models": [{"name": "models/gemini-3.5-flash-lite"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def ok(obj):
    return 200, {"candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(obj)}]},
                                 "finishReason": "STOP"}],
                 "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 7}}


def error(code, status, message, details=None):
    return code, {"error": {"code": code, "status": status, "message": message, "details": details or []}}


@pytest.fixture
def server():
    Fake.script, Fake.requests = [], []
    s = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def provider(url, logs=None):
    km = KeyManager([("key1", "fake-key-one", "p"), ("key2", "fake-key-two", "p")], rpm_limit=100)
    p = GeminiProvider(km, "gemini-3.5-flash-lite", timeout_s=10, sleep=lambda _: None,
                       client_factory=lambda key, t: _default_client_factory(key, t, base_url=url),
                       usage_logger=(logs.append if logs is not None else None))
    return p, km


@pytest.mark.parametrize("schema,reply", [
    (AnswerOut, {"answer": "a", "citations": [], "inferences": [], "insufficient": True}),
    (SummaryOut, {"headline": "h", "key_facts": [], "attention_items": [], "suggested_next_steps": []}),
    (ExtractionOut, {"document_type": "d", "fields": [{"name": "n", "value": "v", "evidence_quote": "v"}]}),
])
def test_sdk_accepts_each_response_schema(server, schema, reply):
    logs = []
    p, _ = provider(server, logs)
    Fake.script = [ok(reply)]
    resp = p.generate("system", "prompt", schema)
    assert schema.model_validate_json(resp.text)
    sent = Fake.requests[0]
    assert "gemini-3.5-flash-lite:generateContent" in sent["path"] and sent["key"] == "fake-key-one"
    cfg = sent["body"]["generationConfig"]
    assert cfg["responseMimeType"] == "application/json" and cfg["maxOutputTokens"] >= 4096
    assert "'default'" not in str(cfg["responseSchema"])
    assert logs[0]["outcome"] == "success" and logs[0]["input_tokens"] == 11


def test_real_sdk_429_triggers_project_cooldown_without_rotation(server):
    p, km = provider(server)
    Fake.script = [error(429, "RESOURCE_EXHAUSTED", "quota", [
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "45s"}])]
    with pytest.raises(AllCredentialsUnavailable):
        p.generate("s", "p")
    assert len(Fake.requests) == 1
    assert km.status()["projects"][0]["cooldown_seconds"] >= 44


def test_real_sdk_invalid_key_rotates(server):
    p, km = provider(server)
    Fake.script = [error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.",
                         [{"reason": "API_KEY_INVALID"}]),
                   ok({"answer": "a", "citations": [], "inferences": [], "insufficient": True})]
    p.generate("s", "p", AnswerOut)
    assert [r["key"] for r in Fake.requests] == ["fake-key-one", "fake-key-two"]
    assert km.status()["keys"][0]["healthy"] is False


def test_service_end_to_end_with_database_usage_logging(client, server):
    """Covers cache, AI-run record and the usage-log write happening while the request session is open."""
    from sqlalchemy import select

    from app.models import APIUsageLog
    from app.services.ai.service import _log_usage

    p, km = provider(server)
    p.usage_logger = _log_usage
    ai = AIService(Settings(_env_file=None, ai_provider="auto"), provider=p, keys=km)
    Fake.script = [ok({"answer": "grounded", "citations": [], "inferences": [], "insufficient": True})]
    with SessionLocal() as db:
        res = ai.run(db, task="t", prompt_version="sdk", prompt="mail a@example.com", schema=AnswerOut,
                     local_fn=lambda: {"answer": "local"})
        assert res.provider == "gemini" and res.data["answer"] == "grounded"
        assert db.scalar(select(APIUsageLog).order_by(APIUsageLog.id.desc())).outcome == "success"
    sent = json.dumps(Fake.requests[0]["body"])
    assert "a@example.com" not in sent and "[EMAIL]" in sent


def chunks(*texts):
    return 200, [{"candidates": [{"content": {"role": "model", "parts": [{"text": t}]}}]} for t in texts]


def test_real_sdk_streams_text_and_sends_history_and_image(server):
    p, _ = provider(server)
    Fake.script = [chunks("Hel", "lo")]
    info: dict = {}
    turns = [("user", ["hi"]), ("model", ["hello"]), ("user", ["look", (b"\x89PNG", "image/png")])]
    assert list(p.stream("system", turns, info)) == ["Hel", "lo"]
    sent = Fake.requests[0]
    assert "streamGenerateContent" in sent["path"] and info["model"] == "gemini-3.5-flash-lite"
    assert [c["role"] for c in sent["body"]["contents"]] == ["user", "model", "user"]
    image = sent["body"]["contents"][2]["parts"][1]
    assert "image/png" in json.dumps(image) and "iVBORw" not in json.dumps(sent["body"]["contents"][:2])
    print("IMAGE_PART", json.dumps(image))


def test_real_sdk_stream_retries_on_the_backup_model_when_overloaded(server):
    km = KeyManager([("key1", "fake-key-one", "p")], rpm_limit=100)
    p = GeminiProvider(km, "gemini-3.5-flash-lite", timeout_s=10, sleep=lambda _: None,
                       fallback_model="gemini-3.1-flash-lite",
                       client_factory=lambda key, t: _default_client_factory(key, t, base_url=server))
    Fake.script = [error(503, "UNAVAILABLE", "high demand"), chunks("ok")]
    info: dict = {}
    assert list(p.stream("s", [("user", ["q"])], info)) == ["ok"]
    assert "gemini-3.1-flash-lite" in Fake.requests[1]["path"] and info["calls"] == 2
    Fake.script = [error(503, "UNAVAILABLE", "x"), error(503, "UNAVAILABLE", "x")]
    with pytest.raises(ProviderError):
        list(p.stream("s", [("user", ["q"])], {}))
    assert len(Fake.requests) == 4  # never more than two calls for one question


def test_real_sdk_stream_rate_limit_is_not_hammered(server):
    p, km = provider(server)
    Fake.script = [error(429, "RESOURCE_EXHAUSTED", "quota")]
    with pytest.raises(AllCredentialsUnavailable):
        list(p.stream("s", [("user", ["q"])], {}))
    assert len(Fake.requests) == 1 and km.status()["projects"][0]["cooldown_seconds"] > 0


def test_knowledge_references_survive_masking_so_citations_can_be_checked():
    """Regression: chunk ids were masked as e-mail addresses, so every live knowledge answer was rejected."""
    from app.services.ai import safety

    kept, _ = safety.redact("[KC-VPP-NAR-001@1.0#02] and KC-VPP-NAR-001@1.0#03")
    assert kept == "[KC-VPP-NAR-001@1.0#02] and KC-VPP-NAR-001@1.0#03"
    masked, counts = safety.redact("jo.o+x@mail.example.co.uk, a@b.io and demo@example.test.")
    assert "@" not in masked and counts["EMAIL"] == 3


def test_real_sdk_whole_reply_comes_from_the_backup_model_in_one_piece(server):
    km = KeyManager([("key1", "fake-key-one", "p")], rpm_limit=100)
    p = GeminiProvider(km, "gemini-3.5-flash-lite", timeout_s=10, sleep=lambda _: None,
                       fallback_model="gemini-3.1-flash-lite",
                       client_factory=lambda key, t: _default_client_factory(key, t, base_url=server))
    Fake.script = [(200, {"candidates": [{"content": {"role": "model", "parts": [{"text": "all of it"}]}}]})]
    assert list(p.stream("s", [("user", ["q"])], {}, max_calls=1, whole=True)) == ["all of it"]
    path = Fake.requests[0]["path"]
    assert "gemini-3.1-flash-lite:generateContent" in path and "stream" not in path


def test_live_check_script_makes_one_paced_request_and_never_prints_a_key(client, server, tmp_path, capsys):
    path = Path(__file__).resolve().parents[2] / "scripts" / "check_gemini.py"
    spec = importlib.util.spec_from_file_location("check_gemini", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    settings = Settings(_env_file=None, ai_provider="auto", gemini_api_key_1="fake-key-one", data_dir=tmp_path)
    Fake.script = [chunks("Rescan the document [1].")]
    code = script.main(settings, lambda key, t: _default_client_factory(key, t, base_url=server))
    out = capsys.readouterr().out
    assert code == 0 and "1 of 1 requests succeeded" in out and "fake-key-one" not in out
