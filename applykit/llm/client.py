"""One small interface over Groq and Gemini.

    client = get_client()
    text = client.complete(messages, temperature=0.3)
    obj  = client.structured(messages, MyModel, fast=True)

`messages` is a list of {"role": "system"|"user"|"assistant", "content": str}.
API keys are read from the environment and never logged.
"""
from __future__ import annotations

import json
import os
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

import settings

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class RateLimitError(LLMError):
    """Raised when the provider keeps returning 429/5xx after all retries."""


def _status_code(exc: Exception) -> int | None:
    for attr in ("status_code", "code", "status"):
        v = getattr(exc, attr, None)
        if isinstance(v, int):
            return v
    resp = getattr(exc, "response", None)
    return getattr(resp, "status_code", None)


def _retryable(exc: Exception) -> bool:
    code = _status_code(exc)
    if code is not None:
        return code == 429 or 500 <= code < 600
    name = type(exc).__name__.lower()
    return "connection" in name or "timeout" in name


_backoff = wait_exponential(multiplier=2, min=2, max=60)


def _wait(retry_state) -> float:
    """Use the provider's retry-after hint when it gives one (Groq does on 429), else back off."""
    exc = retry_state.outcome.exception()
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) or {}
    for key in ("retry-after", "x-ratelimit-reset-tokens"):
        v = headers.get(key) if hasattr(headers, "get") else None
        if v:
            m = re.match(r"([\d.]+)(ms|s)?", str(v))
            if m:
                secs = float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)
                return min(max(secs + 0.5, 1.0), 65.0)
    return _backoff(retry_state)


_retry = retry(
    retry=retry_if_exception(_retryable),
    wait=_wait,
    stop=stop_after_attempt(8),
    reraise=True,
)


class LLMClient:
    provider: str = ""

    def __init__(self, model: str, fast_model: str):
        self.model = model
        self.fast_model = fast_model

    # ---- provider hooks -------------------------------------------------
    def _call(self, messages: list[dict], model: str, temperature: float, json_mode: bool,
              max_tokens: int) -> str:
        raise NotImplementedError

    # ---- public API -----------------------------------------------------
    def complete(self, messages: list[dict], *, fast: bool = False, temperature: float = 0.3,
                 json_mode: bool = False, max_tokens: int = 2000) -> str:
        model = self.fast_model if fast else self.model
        try:
            return _retry(self._call)(messages, model, temperature, json_mode, max_tokens)
        except Exception as exc:  # noqa: BLE001
            if _retryable(exc):
                detail = str(exc)
                if "per day" in detail or "TPD" in detail or "RPD" in detail:
                    wait = re.search(r"try again in ([\w.]+)", detail)
                    raise RateLimitError(
                        f"{self.provider}'s daily limit for {model} is used up"
                        + (f" (try again in about {wait.group(1)})" if wait else "")
                        + ". It refills over 24 hours. Messages without AI options still work; "
                          "or switch the model or LLM_PROVIDER in .env.") from exc
                raise RateLimitError(
                    f"{self.provider} is rate limiting or unavailable ({_status_code(exc) or type(exc).__name__}). "
                    "Wait a minute and try again, or switch LLM_PROVIDER in .env."
                ) from exc
            raise LLMError(f"{self.provider} call failed: {type(exc).__name__}: {exc}") from exc

    def structured(self, messages: list[dict], schema: type[T], *, fast: bool = False,
                   temperature: float = 0.0, max_tokens: int = 3000) -> T:
        schema_text = json.dumps(schema.model_json_schema(), indent=None)
        msgs = list(messages)
        msgs.append({"role": "user", "content":
                     "Reply with ONE JSON object only, no prose, matching this JSON schema:\n" + schema_text})
        raw = self.complete(msgs, fast=fast, temperature=temperature, json_mode=True, max_tokens=max_tokens)
        try:
            return schema.model_validate_json(_extract_json(raw))
        except (ValidationError, ValueError) as err:
            msgs += [{"role": "assistant", "content": raw},
                     {"role": "user", "content":
                      f"That JSON did not validate:\n{err}\nReturn the corrected JSON object only."}]
            raw = self.complete(msgs, fast=fast, temperature=temperature, json_mode=True, max_tokens=max_tokens)
            try:
                return schema.model_validate_json(_extract_json(raw))
            except (ValidationError, ValueError) as err2:
                raise LLMError(f"Model returned invalid {schema.__name__} twice: {err2}") from err2


def _extract_json(raw: str) -> str:
    raw = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S)
    if fence:
        raw = fence.group(1).strip()
    if not raw.startswith("{"):
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end == -1:
            raise ValueError("no JSON object found")
        raw = raw[start:end + 1]
    return raw


class GroqClient(LLMClient):
    provider = "Groq"

    def __init__(self, model: str, fast_model: str):
        super().__init__(model, fast_model)
        from groq import Groq
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise LLMError("GROQ_API_KEY is not set in .env")
        self._sdk = Groq(api_key=key, max_retries=0)

    def _call(self, messages, model, temperature, json_mode, max_tokens):
        kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
        base = {"max_completion_tokens": max_tokens}
        if "gpt-oss" in model:  # reasoning model: keep thinking short to save tokens and time
            base["reasoning_effort"] = settings.config().get("reasoning_effort", "low")
        try:
            resp = self._sdk.chat.completions.create(
                model=model, messages=messages, temperature=temperature, **base, **kwargs)
        except Exception as exc:  # noqa: BLE001
            # Reasoning models sometimes trip Groq's strict JSON validator. We parse and
            # validate the JSON ourselves, so retry once without the strict mode.
            if json_mode and "json_validate_failed" in str(exc):
                resp = self._sdk.chat.completions.create(
                    model=model, messages=messages, temperature=temperature, **base)
            else:
                raise
        return resp.choices[0].message.content or ""


class GeminiClient(LLMClient):
    provider = "Gemini"

    def __init__(self, model: str, fast_model: str):
        super().__init__(model, fast_model)
        from google import genai
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise LLMError("GEMINI_API_KEY is not set in .env")
        self._sdk = genai.Client(api_key=key)

    def _call(self, messages, model, temperature, json_mode, max_tokens):
        from google.genai import types
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system") or None
        contents = [types.Content(role="model" if m["role"] == "assistant" else "user",
                                  parts=[types.Part(text=m["content"])])
                    for m in messages if m["role"] != "system"]
        cfg = types.GenerateContentConfig(
            system_instruction=system, temperature=temperature, max_output_tokens=max_tokens,
            response_mime_type="application/json" if json_mode else None)
        resp = self._sdk.models.generate_content(model=model, contents=contents, config=cfg)
        return resp.text or ""


_client: LLMClient | None = None
_client_key: tuple | None = None


def get_client() -> LLMClient:
    """Return a cached client for the provider currently set in .env."""
    global _client, _client_key
    model, fast = settings.model_names()
    key = (settings.provider(), model, fast)
    if _client is None or _client_key != key:
        cls = GeminiClient if settings.provider() == "gemini" else GroqClient
        _client, _client_key = cls(model, fast), key
    return _client
