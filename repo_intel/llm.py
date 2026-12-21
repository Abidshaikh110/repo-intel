"""Shared Groq/LLM plumbing: model construction, retries, error types."""

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any

from . import config

log = logging.getLogger(__name__)

# One request at a time per process keeps us inside Groq's per-minute limits.
_LLM_LOCK = threading.Lock()

MAX_RATE_LIMIT_RETRIES = 3
EMPTY_RESPONSE_RETRIES = 1
MAX_OUTPUT_TOKENS = 2048

# Indirection so tests can run without real waiting.
_sleep = time.sleep


class LLMError(RuntimeError):
    """Base class for model-call failures with a user-presentable message."""


class RateLimitExceeded(LLMError):
    """The provider kept rate-limiting us after all retries."""


class EmptyResponseError(LLMError):
    """The model returned no text, even after a retry."""


def build_llm(
    model: str | None = None,
    api_key: str | None = None,
    max_tokens: int = MAX_OUTPUT_TOKENS,
):
    """Create a chat model client for the configured provider."""
    if config.LLM_PROVIDER == "ollama":
        return _build_ollama(model, max_tokens)
    return _build_groq(model, api_key, max_tokens)



def _build_groq(model, api_key, max_tokens):
    from langchain_groq import ChatGroq

    model = model or config.GROQ_MODEL

    # An explicitly supplied key takes precedence, including an empty key.
    key = config.GROQ_API_KEY if api_key is None else api_key

    if not key or not key.strip():
        raise ValueError(
            "GROQ_API_KEY is missing. Add it to your .env file."
        )

    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": 0,
        "max_tokens": max_tokens,
        "api_key": key,
    }

    if "gpt-oss" in model.lower():
        kwargs["reasoning_effort"] = "low"
        kwargs["model_kwargs"] = {"include_reasoning": False}

    return ChatGroq(**kwargs)
    # Reasoning controls only exist on reasoning models such as gpt-oss.
    if "gpt-oss" in model.lower():
        kwargs["reasoning_effort"] = "low"
        kwargs["model_kwargs"] = {"include_reasoning": False}
    return ChatGroq(**kwargs)


def _build_ollama(model, max_tokens):
    try:
        from langchain_ollama import ChatOllama
    except ImportError as exc:
        raise ValueError(
            "LLM_PROVIDER=ollama needs the optional package: "
            "pip install -r requirements-ollama.txt"
        ) from exc

    return ChatOllama(
        model=model or config.OLLAMA_MODEL,
        base_url=config.OLLAMA_BASE_URL,
        temperature=0,
        num_predict=max_tokens,
    )


def is_rate_limit_error(error: BaseException) -> bool:
    """Detect provider rate limiting from the exception type or status code."""
    if getattr(error, "status_code", None) == 429:
        return True
    response = getattr(error, "response", None)
    if getattr(response, "status_code", None) == 429:
        return True
    if type(error).__name__ == "RateLimitError":
        return True
    message = str(error).lower()
    return "rate_limit_exceeded" in message or "rate limit reached" in message


def retry_delay(error: BaseException, attempt: int) -> float:
    """Seconds to wait: the provider's hint if present, else linear backoff."""
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None)
    if headers:
        hinted = headers.get("retry-after")
        try:
            if hinted is not None:
                return min(float(hinted) + 1.0, 90.0)
        except (TypeError, ValueError):
            pass

    message = str(error)
    for pattern in (
        r"try again in (?:(\d+)m)?([0-9.]+)s",
        r"retry after ([0-9.]+)",
        r"retry-after[: ]+([0-9.]+)",
    ):
        match = re.search(pattern, message, re.IGNORECASE)
        if not match:
            continue
        try:
            *minutes, seconds = match.groups()
            total = float(seconds) + 60.0 * float(minutes[0] if minutes and minutes[0] else 0)
            return min(total + 1.0, 90.0)
        except ValueError:
            continue
    return min(5.0 * (attempt + 1), 30.0)


def invoke_with_retry(runnable, inputs, operation: str) -> str:
    """Invoke a LangChain runnable and return non-empty text.

    Rate limits are retried with the provider's suggested delay; an empty
    answer is retried once. Other errors propagate unchanged.
    """
    empty_attempts = 0
    rate_attempts = 0
    while True:
        try:
            with _LLM_LOCK:
                result = runnable.invoke(inputs)
        except Exception as error:  # noqa: BLE001 - classified below
            if not is_rate_limit_error(error):
                raise
            if rate_attempts >= MAX_RATE_LIMIT_RETRIES:
                raise RateLimitExceeded(
                    f"The model provider kept rate-limiting during {operation} after "
                    f"{MAX_RATE_LIMIT_RETRIES} retries. Wait a little and try again."
                ) from error
            delay = retry_delay(error, rate_attempts)
            rate_attempts += 1
            log.warning(
                "Rate limited during %s; retrying in %.1fs (%d/%d)",
                operation, delay, rate_attempts, MAX_RATE_LIMIT_RETRIES,
            )
            _sleep(delay)  # lock is released while waiting
            continue

        text = getattr(result, "content", result)
        if text is not None and str(text).strip():
            return str(text)

        if empty_attempts >= EMPTY_RESPONSE_RETRIES:
            raise EmptyResponseError(
                f"The model returned an empty response during {operation} after one "
                "retry. Try again, or choose another model."
            )
        empty_attempts += 1
        log.warning("Empty response during %s; retrying once", operation)
        _sleep(2)
