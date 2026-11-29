"""AI orchestration: cache -> redact -> Gemini -> validate (one repair) -> local deterministic fallback.

Every call is recorded in ai_runs with provider, model, prompt version, input hash, sources and validation status.
The AI layer returns text/data only; it has no ability to change case state.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.models import AICache, AIRun, APIUsageLog
from app.services.ai import safety
from app.services.ai.gemini import GeminiProvider, ProviderError
from app.services.ai.keys import AllCredentialsUnavailable, KeyManager

LOCAL_MODEL = "local-deterministic-v1"


@dataclass
class AIResult:
    data: dict
    provider: str  # gemini | local
    model: str
    cached: bool
    validation_status: str
    ai_run_id: int
    notice: str | None = None


def _log_usage(entry: dict) -> None:
    with session_scope() as db:
        db.add(APIUsageLog(**entry))


class AIService:
    def __init__(self, settings: Settings, provider: GeminiProvider | None = None, keys: KeyManager | None = None):
        self.settings = settings
        self.keys = keys or KeyManager(
            settings.gemini_keys(), rpm_limit=settings.gemini_rpm_limit,
            daily_budget=settings.gemini_daily_request_budget, base_cooldown=settings.gemini_base_cooldown_seconds,
            max_cooldown=settings.gemini_max_cooldown_seconds, min_interval=settings.gemini_min_interval_seconds,
            state_path=settings.data_dir / "ai_quota.json", tpm_limit=settings.gemini_tpm_limit)
        if provider is not None:
            self.provider = provider
        elif settings.ai_provider != "mock" and self.keys.configured:
            self.provider = GeminiProvider(
                self.keys, settings.gemini_model, timeout_s=settings.gemini_request_timeout,
                max_retries=settings.gemini_max_retries, max_concurrent=settings.gemini_max_concurrent_requests,
                max_wait_s=settings.gemini_max_wait_seconds, usage_logger=_log_usage,
                fallback_model=settings.gemini_fallback_model)
        else:
            self.provider = None
        self.last_error: str | None = None

    def status(self) -> dict:
        mode = "gemini" if self.provider else "local"
        available = self.keys.any_available() if self.provider else False
        message = ("Local deterministic mode (no Gemini key configured or AI_PROVIDER=mock). No external calls."
                   if not self.provider else
                   "Gemini available; local fallback on errors." if available else
                   "Gemini quota or credentials unavailable; using local fallback. Rule evaluation is unaffected.")
        return {"mode": mode, "model": self.settings.gemini_model if self.provider else LOCAL_MODEL,
                "gemini_available": available, "message": message, "last_error": self.last_error,
                **self.keys.status()}

    def run(self, db: Session, *, task: str, prompt_version: str, prompt: str, schema: type[BaseModel],
            local_fn: Callable[[], dict], instructions: str = "", case_ref: str | None = None,
            case_version: int | None = None, retrieved_refs: list | None = None,
            validator: Callable[[dict], str | None] | None = None, max_output_tokens: int = 4096,
            requested_by: str = "system", allow_external: bool = True) -> AIResult:
        """`validator` returns an error string for semantically invalid output (e.g. unknown citations)."""
        refs = retrieved_refs or []
        redacted, pii = safety.redact(prompt)
        use_gemini = self.provider is not None and allow_external
        model = self.settings.gemini_model if use_gemini else LOCAL_MODEL
        input_hash = hashlib.sha256(json.dumps(
            [task, prompt_version, redacted, instructions, case_ref, case_version], sort_keys=True).encode()).hexdigest()
        cache_key = hashlib.sha256(f"{model}|{input_hash}".encode()).hexdigest()

        def record(data, provider, status, *, cached=False, error=None, raw=None, latency=None) -> AIRun:  # noqa: ANN001
            run = AIRun(task=task, provider=provider, model=model if provider == "gemini" else LOCAL_MODEL,
                        prompt_version=prompt_version, input_hash=input_hash, case_ref=case_ref,
                        case_version=case_version, retrieved_refs=refs, output=data, validation_status=status,
                        cached=cached, error=error, raw_output_redacted=raw, latency_ms=latency,
                        requested_by=requested_by)
            db.add(run)
            db.commit()
            return run

        if use_gemini:
            hit = db.scalar(select(AICache).where(AICache.cache_key == cache_key))
            if hit:
                run = record(hit.output, "gemini", "valid", cached=True)
                return AIResult(hit.output, "gemini", model, True, "valid", run.id)

        notice = None
        error = None
        raw_text = None
        started = time.perf_counter()
        if use_gemini:
            system = f"{safety.BASE_SYSTEM}\n\nTask: {instructions}"
            attempt_prompt = redacted
            try:
                calls_left = self.settings.gemini_max_calls_per_turn
                for attempt in (1, 2):  # one bounded repair retry
                    if calls_left <= 0:
                        break
                    resp = self.provider.generate(system, attempt_prompt, schema, max_output_tokens,
                                                  max_calls=calls_left)
                    calls_left -= resp.calls
                    raw_text = safety.redact(resp.text)[0][:4000]
                    try:
                        data = schema.model_validate_json(resp.text).model_dump()
                        problem = validator(data) if validator else None
                    except ValidationError as e:
                        data, problem = None, f"schema validation failed: {e.error_count()} error(s)"
                    if data is not None and not problem:
                        status = "valid" if attempt == 1 else "repaired"
                        db.add(AICache(cache_key=cache_key, task=task, output=data))
                        run = record(data, "gemini", status, raw=raw_text,
                                     latency=round((time.perf_counter() - started) * 1000, 1))
                        self.last_error = None
                        return AIResult(data, "gemini", model, False, status, run.id)
                    error = problem
                    attempt_prompt = (f"{redacted}\n\nYour previous answer was rejected: {problem}. "
                                      "Return only JSON that satisfies the schema and the rules.")
                record(None, "gemini", "invalid", error=error, raw=raw_text)
                notice = ("AI output failed validation and was discarded; showing the local deterministic result. "
                          "Review required.")
            except (AllCredentialsUnavailable, ProviderError) as e:
                error = str(e)
                notice = f"{error} Showing the local deterministic result instead."
            except Exception as e:  # never let the AI layer break a workflow
                error = f"{type(e).__name__}"
                notice = "Unexpected AI error. Showing the local deterministic result instead."
            self.last_error = error

        data = schema.model_validate(local_fn()).model_dump()
        status = "fallback" if use_gemini else "valid"
        run = record(data, "local", status, error=error,
                     latency=round((time.perf_counter() - started) * 1000, 1))
        return AIResult(data, "local", LOCAL_MODEL, False, status, run.id, notice)


@lru_cache
def get_ai_service() -> AIService:
    return AIService(get_settings())
