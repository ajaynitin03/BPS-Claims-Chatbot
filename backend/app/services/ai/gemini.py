"""Gemini Developer API provider (official google-genai SDK). Backend only; keys never leave this process."""
from __future__ import annotations

import random
import re
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from app.services.ai.keys import AllCredentialsUnavailable, Credential, KeyManager


class ProviderError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    calls: int = 1  # requests that counted against quota to get this answer
    model: str = ""


def estimate_tokens(*texts: str) -> int:
    return sum(len(t) for t in texts) // 4 + 1  # the usual rough rule for English text


UsageLogger = Callable[[dict], None]


def _default_client_factory(api_key: str, timeout_s: int, base_url: str | None = None):
    from google import genai
    from google.genai import types
    # SDK-level retries are disabled: this module owns retry/cooldown so a 429 is never hammered.
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(
        base_url=base_url, timeout=timeout_s * 1000, retry_options=types.HttpRetryOptions(attempts=1)))


def _error_code(e: Exception) -> int | None:
    code = getattr(e, "code", None)
    return code if isinstance(code, int) else None


def _is_invalid_key(e: Exception, code: int | None) -> bool:
    text = f"{getattr(e, 'details', '')} {getattr(e, 'message', '')} {e}"
    return code in (401, 403) or (code == 400 and ("API_KEY_INVALID" in text or "API key not valid" in text))


def _retry_delay(e: Exception) -> float | None:
    m = re.search(r"retryDelay['\"]?\s*:\s*['\"](\d+(?:\.\d+)?)s", str(getattr(e, "details", e)))
    return float(m.group(1)) if m else None


def _is_daily_quota(e: Exception) -> bool:
    return "PerDay" in str(getattr(e, "details", e))


def _sanitise(msg: str, keys: list[str]) -> str:
    for k in keys:
        if k:
            msg = msg.replace(k, "[REDACTED_KEY]")
    return re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[REDACTED_KEY]", msg)[:300]


class GeminiProvider:
    name = "gemini"

    def __init__(self, keys: KeyManager, model: str, timeout_s: int = 60, max_retries: int = 3,
                 max_concurrent: int = 1, client_factory=_default_client_factory,  # noqa: ANN001
                 sleep: Callable[[float], None] = time.sleep, usage_logger: UsageLogger | None = None,
                 max_wait_s: float = 0.0, fallback_model: str = ""):
        self.keys = keys
        self.model = model
        self.fallback_model = fallback_model if fallback_model != model else ""
        self.timeout_s = timeout_s
        self.max_wait_s = max_wait_s  # how long one request may queue for a free quota slot
        self.max_retries = max(1, max_retries)
        self.client_factory = client_factory
        self.sleep = sleep
        self.usage_logger = usage_logger or (lambda _: None)
        self._semaphore = threading.BoundedSemaphore(max(1, max_concurrent))
        self._clients: dict[str, object] = {}

    def _client(self, cred: Credential):  # noqa: ANN202
        if cred.alias not in self._clients:
            self._clients[cred.alias] = self.client_factory(cred.key, self.timeout_s)
        return self._clients[cred.alias]

    def _log(self, cred: Credential, outcome: str, code: int | None, started: float, resp: LLMResponse | None = None,
             model: str | None = None):
        self.usage_logger({"key_alias": cred.alias, "project_group": cred.project, "model": model or self.model,
                           "outcome": outcome, "status_code": code,
                           "input_tokens": resp.input_tokens if resp else None,
                           "output_tokens": resp.output_tokens if resp else None,
                           "latency_ms": round((time.perf_counter() - started) * 1000, 1)})

    def _classify(self, e: Exception, cred: Credential, model: str, started: float) -> tuple[int | None, str, str]:
        """Records the failure. Returns (status code, safe message, kind); raises for errors not worth retrying."""
        code = _error_code(e)
        message = _sanitise(str(e), [c.key for c in self.keys.credentials])
        if code == 429:
            if _is_daily_quota(e):
                self.keys.report_daily_exhausted(cred)
            else:
                self.keys.report_rate_limited(cred, _retry_delay(e))
            self._log(cred, "rate_limited", code, started, model=model)
            return code, message, "rate_limited"
        if _is_invalid_key(e, code):
            self.keys.report_invalid(cred)
            self._log(cred, "invalid_key", code, started, model=model)
            return code, message, "invalid_key"
        if code == 404:
            self.keys.report_failure(cred, "model_unavailable")
            self._log(cred, "model_unavailable", code, started, model=model)
            raise ProviderError(f"Model '{model}' is not available for this key. "
                                "Set GEMINI_MODEL to an available free-tier model.") from None
        if code is not None and 400 <= code < 500:
            self.keys.report_failure(cred, "client_error")
            self._log(cred, "error", code, started, model=model)
            raise ProviderError(f"Gemini rejected the request ({code}).") from None
        self.keys.report_failure(cred, "server_error" if code else "timeout_or_network")
        self._log(cred, "server_error" if code else "timeout", code, started, model=model)
        return code, message, "transient"

    def _backoff(self, attempt: int) -> None:
        self.sleep(min(8.0, 0.5 * 2 ** (attempt - 1)) * (1 + random.random() * 0.3))

    def stream(self, system: str, turns: list[tuple[str, list]], info: dict, *, estimate: int = 0,
               max_calls: int = 2, max_output_tokens: int = 4096,
               on_wait: Callable[[float, str], None] | None = None, whole: bool = False) -> Iterator[str]:
        """Yields the reply as it is written. `turns` is [(role, parts)]; a part is text or (bytes, mime type).

        A failed request is retried only while nothing has been shown yet. `info` receives model and token counts.
        `whole` asks for the finished reply in one piece from the backup model: it arrives complete or not at all.
        """
        if not self._semaphore.acquire(blocking=False):
            if on_wait:
                on_wait(0.0, "finishing another request")
            self._semaphore.acquire()
        try:
            yield from self._stream(system, turns, info, estimate, max_calls, max_output_tokens, on_wait, whole)
        finally:
            self._semaphore.release()

    def _stream(self, system, turns, info, estimate, max_calls, max_output_tokens, on_wait, whole):  # noqa: ANN001
        from google.genai import types
        contents = [types.Content(role=role, parts=[
            types.Part.from_text(text=p) if isinstance(p, str) else types.Part.from_bytes(data=p[0], mime_type=p[1])
            for p in parts]) for role, parts in turns]
        config = types.GenerateContentConfig(system_instruction=system, max_output_tokens=max_output_tokens)
        model, calls, last_error = (self.fallback_model or self.model) if whole else self.model, 0, "unknown error"
        tried_invalid: set[str] = set()
        while calls < max_calls:
            cred = self.keys.acquire(exclude_aliases=tried_invalid, max_wait=self.max_wait_s, tokens=estimate,
                                     on_wait=on_wait)
            calls += 1
            started, shown, usage = time.perf_counter(), False, None
            try:
                models = self._client(cred).models
                for chunk in ([models.generate_content(model=model, contents=contents, config=config)] if whole else
                              models.generate_content_stream(model=model, contents=contents, config=config)):
                    usage = getattr(chunk, "usage_metadata", None) or usage
                    text = chunk.text
                    if text:
                        shown = True
                        info["model"] = model
                        yield text
            except GeneratorExit:  # the person pressed stop: the request still used quota, so record it
                self._log(cred, "cancelled", None, started, model=model)
                raise
            except Exception as e:  # classified below
                _, last_error, kind = self._classify(e, cred, model, started)
                if shown:
                    raise ProviderError("The reply was cut off by a Gemini error.") from None
                if kind == "invalid_key":
                    tried_invalid.add(cred.alias)
                    calls -= 1
                elif kind == "transient":
                    model = self.fallback_model or model
                    if calls < max_calls:
                        self._backoff(calls)
                continue
            if not shown:
                raise ProviderError("Gemini returned an empty reply.")
            info["calls"] = calls
            resp = LLMResponse("", getattr(usage, "prompt_token_count", None),
                               getattr(usage, "candidates_token_count", None))
            self.keys.report_success(cred)
            self._log(cred, "success", 200, started, resp, model=model)
            return
        if not self.keys.any_available():
            raise AllCredentialsUnavailable("Gemini quota or credentials exhausted.")
        raise ProviderError(f"Gemini request failed after retries: {last_error}")

    def generate(self, system: str, prompt: str, schema: type | None = None, max_output_tokens: int = 4096,
                 max_calls: int | None = None) -> LLMResponse:
        with self._semaphore:  # one queue for every AI request in the process
            return self._generate(system, prompt, schema, max_output_tokens, max_calls)

    def _generate(self, system: str, prompt: str, schema: type | None, max_output_tokens: int,
                  max_calls: int | None) -> LLMResponse:
        from google.genai import types
        config = types.GenerateContentConfig(
            system_instruction=system, max_output_tokens=max_output_tokens,  # includes any model reasoning tokens
            response_mime_type="application/json" if schema else None,
            response_schema=schema)
        tried_invalid: set[str] = set()
        transient_attempts = 0
        calls = 0
        model = self.model
        estimate = estimate_tokens(system, prompt)
        last_error = "unknown error"
        # bounded: each key may be found invalid once, plus max_retries transient attempts
        for _ in range(self.max_retries + len(self.keys.credentials)):
            if max_calls is not None and calls >= max_calls:
                break
            # raises AllCredentialsUnavailable
            cred = self.keys.acquire(exclude_aliases=tried_invalid, max_wait=self.max_wait_s, tokens=estimate)
            calls += 1
            started = time.perf_counter()
            try:
                raw = self._client(cred).models.generate_content(model=model, contents=prompt, config=config)
                usage = getattr(raw, "usage_metadata", None)
                resp = LLMResponse(text=raw.text or "",
                                   input_tokens=getattr(usage, "prompt_token_count", None),
                                   output_tokens=getattr(usage, "candidates_token_count", None), calls=calls,
                                   model=model)
                self.keys.report_success(cred)
                self._log(cred, "success", 200, started, resp, model=model)
                return resp
            except Exception as e:  # classified below
                code, last_error, kind = self._classify(e, cred, model, started)
                if kind == "rate_limited":
                    continue  # next acquire() only succeeds for a DIFFERENT project bucket
                if kind == "invalid_key":
                    tried_invalid.add(cred.alias)
                    calls -= 1  # a rejected key does not use quota
                    continue
                # 5xx, timeouts, network errors: transient
                transient_attempts += 1
                model = self.fallback_model or model  # an overloaded model: try the backup next
                if transient_attempts >= self.max_retries:
                    break
                self._backoff(transient_attempts)
        if not self.keys.any_available():
            raise AllCredentialsUnavailable("Gemini quota or credentials exhausted.")
        raise ProviderError(f"Gemini request failed after retries: {last_error}")
