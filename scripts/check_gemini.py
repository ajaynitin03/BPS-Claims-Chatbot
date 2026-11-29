"""Live check of the Gemini connection: one model listing and three small requests, paced like the app.

Run from the project root:  backend\\.venv\\Scripts\\python.exe scripts\\check_gemini.py
Sends only made-up text. Never prints a key. The three requests count against today's quota.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import Settings, get_settings  # noqa: E402
from app.services.ai.gemini import _default_client_factory, _sanitise  # noqa: E402
from app.services.ai.service import AIService  # noqa: E402
from app.services.ai.tasks import AnswerOut, ExtractionOut, SummaryOut  # noqa: E402

NOTE = "The demo folder for synthetic case DEMO-1 is green and holds two made-up documents."
CHECKS = [
    ("Question answering", AnswerOut, f"QUESTION: What colour is the demo folder?\nSOURCE [S1]: {NOTE}"),
    ("Summary", SummaryOut, f"Summarise this note.\n{NOTE}"),
    ("Document reading", ExtractionOut, f"Extract the fields from this note, quoting the text.\n{NOTE}"),
]


def overriding_variables(env_file: Path) -> list[str]:
    """GEMINI_* variables in this terminal that disagree with .env (they win over the file)."""
    if not env_file.exists():
        return []
    in_file = dict(line.split("=", 1) for line in env_file.read_text(encoding="utf-8").splitlines()
                   if line.startswith("GEMINI_") and "=" in line)
    return sorted(k for k, v in in_file.items() if k in os.environ and os.environ[k] != v.strip())


def main(settings: Settings | None = None, client_factory=_default_client_factory) -> int:  # noqa: ANN001
    if settings is None:
        stale = overriding_variables(ROOT / ".env")
        if stale:
            print(f"WARNING  This terminal overrides .env for: {', '.join(stale)}.\n"
                  "         Close it and open a new terminal, then run this again.\n")
        settings = get_settings()
    ai = AIService(settings)
    if ai.provider is None:
        print("No Gemini key is in use. Put it after GEMINI_API_KEY_1= in .env (and keep AI_PROVIDER=auto).")
        return 2
    ai.provider.client_factory = client_factory
    ai.provider.usage_logger = lambda _: None
    keys = [c.key for c in ai.keys.credentials]
    print(f"Model: {settings.gemini_model} (backup: {settings.gemini_fallback_model or 'none'}) | one request every {settings.gemini_min_interval_seconds}s, "
          f"max {settings.gemini_rpm_limit}/minute, {settings.gemini_daily_request_budget}/day\n")

    try:
        client = client_factory(keys[0], settings.gemini_request_timeout)
        available = sorted(m.name.removeprefix("models/") for m in client.models.list())
    except Exception as e:  # reported, not raised: a traceback could echo request details
        print(f"FAIL  Could not list models: {_sanitise(str(e), keys)}")
        return 1
    if settings.gemini_model not in available:
        lite = ", ".join(n for n in available if "flash" in n) or "none"
        print(f"FAIL  {settings.gemini_model} is not offered to this key. Flash models offered: {lite}")
        return 1
    print(f"OK    Key accepted and {settings.gemini_model} is available.")

    failures, last = 0, None
    for name, schema, prompt in CHECKS:
        try:
            resp = ai.provider.generate("Use only the text supplied.", prompt, schema,
                                        max_calls=settings.gemini_max_calls_per_turn)
            now = time.monotonic()
            gap = f", {now - last:.1f}s after the previous one" if last else ""
            last = now
            schema.model_validate_json(resp.text)
            via = "" if resp.model == settings.gemini_model else f" via backup {resp.model}"
            print(f"OK    {name}: valid reply{via} ({resp.input_tokens} tokens in, {resp.output_tokens} out{gap}).")
        except Exception as e:  # every outcome is reported
            failures += 1
            print(f"FAIL  {name}: {_sanitise(str(e), keys)}")

    used = sum(p["requests_today"] for p in ai.keys.status()["projects"])
    print(f"\n{len(CHECKS) - failures} of {len(CHECKS)} requests succeeded. Requests counted today: {used}.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
