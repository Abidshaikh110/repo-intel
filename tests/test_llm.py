import pytest

from repo_intel import llm
from repo_intel.llm import (
    EmptyResponseError,
    RateLimitExceeded,
    build_llm,
    invoke_with_retry,
    is_rate_limit_error,
    retry_delay,
)


class RateLimit(Exception):
    status_code = 429


class FakeRunnable:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def invoke(self, inputs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def test_rate_limit_detected_by_status_not_substring():
    assert is_rate_limit_error(RateLimit("x"))
    assert is_rate_limit_error(Exception("Error code: rate_limit_exceeded"))
    # Regression: a bare "429" inside unrelated text used to count as a rate limit.
    assert not is_rate_limit_error(Exception("could not open file src/f429.py"))
    assert not is_rate_limit_error(ValueError("bad"))


def test_retry_delay_hints():
    assert retry_delay(Exception("Please try again in 7.5s"), 0) == pytest.approx(8.5)
    assert retry_delay(Exception("try again in 2m10.5s"), 0) == pytest.approx(90.0)  # capped
    assert retry_delay(Exception("try again in 1m5s"), 0) == pytest.approx(66.0)
    assert retry_delay(Exception("nothing useful"), 1) == 10.0

    class Resp:
        headers = {"retry-after": "4"}

    err = RateLimit("x")
    err.response = Resp()
    assert retry_delay(err, 0) == 5.0


def test_retries_then_succeeds(monkeypatch):
    waits = []
    monkeypatch.setattr(llm, "_sleep", waits.append)
    r = FakeRunnable([RateLimit("try again in 1s"), RateLimit("try again in 1s"), "ok"])
    assert invoke_with_retry(r, {}, "op") == "ok"
    assert r.calls == 3 and waits == [2.0, 2.0]


def test_gives_up_after_max_retries():
    r = FakeRunnable([RateLimit("x")] * (llm.MAX_RATE_LIMIT_RETRIES + 1))
    with pytest.raises(RateLimitExceeded):
        invoke_with_retry(r, {}, "op")
    assert r.calls == llm.MAX_RATE_LIMIT_RETRIES + 1


def test_non_rate_limit_errors_propagate_immediately():
    r = FakeRunnable([KeyError("boom"), "never"])
    with pytest.raises(KeyError):
        invoke_with_retry(r, {}, "op")
    assert r.calls == 1


def test_empty_response_retried_once_then_typed_error():
    assert invoke_with_retry(FakeRunnable(["", "fine"]), {}, "op") == "fine"
    r = FakeRunnable(["  ", None])
    with pytest.raises(EmptyResponseError):
        invoke_with_retry(r, {}, "op")
    assert r.calls == 2


def test_message_objects_are_unwrapped():
    from langchain_core.messages import AIMessage

    assert invoke_with_retry(FakeRunnable([AIMessage(content="hello")]), {}, "op") == "hello"


def test_build_llm_requires_key_and_model_specific_options():
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        build_llm("openai/gpt-oss-20b", api_key="")
    oss = build_llm("openai/gpt-oss-20b", api_key="k")
    assert oss.reasoning_effort == "low"
    other = build_llm("llama-3.3-70b-versatile", api_key="k")
    assert not getattr(other, "reasoning_effort", None)
    assert "include_reasoning" not in (other.model_kwargs or {})
