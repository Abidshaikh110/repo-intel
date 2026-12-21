import pytest

from repo_intel import config
from repo_intel.analysis_tools import detect_primary_language, language_counts
from repo_intel.ratelimit import SlidingWindowLimiter


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_limiter_blocks_then_recovers():
    clock = Clock()
    lim = SlidingWindowLimiter(2, window=60, clock=clock)
    assert lim.allow() and lim.allow() and not lim.allow()
    assert lim.retry_after() == pytest.approx(60)
    clock.now = 30
    assert not lim.allow() and lim.retry_after() == pytest.approx(30)
    clock.now = 61
    assert lim.allow()
    assert lim.retry_after() == 0


def test_limiter_zero_means_unlimited():
    lim = SlidingWindowLimiter(0)
    assert all(lim.allow() for _ in range(1000)) and lim.retry_after() == 0


def test_primary_language_ignores_docs_and_data():
    paths = ["README.md", "docs/a.md", "docs/b.md", "x.json", "src/a.py", "src/b.py", "ui.js"]
    assert detect_primary_language(paths) == "Python"
    assert detect_primary_language(["README.md", "a.json"]) == "unknown"


def test_language_counts_labels():
    counts = language_counts(["a.py", "b.py", "c.md", "d.tsx", "Makefile", "e.weird"])
    assert counts == {"Python": 2, "Markdown": 1, "React/TS": 1, "Other": 1, "WEIRD": 1}


def test_int_settings_fall_back_on_garbage(monkeypatch):
    monkeypatch.setenv("SOME_LIMIT", "not-a-number")
    assert config._int_setting("SOME_LIMIT", 7) == 7
    monkeypatch.setenv("SOME_LIMIT", "-5")
    assert config._int_setting("SOME_LIMIT", 7, minimum=0) == 0
    monkeypatch.setenv("SOME_FLAG", "Yes")
    assert config._bool_setting("SOME_FLAG") is True


def test_config_does_not_require_streamlit(monkeypatch):
    import subprocess
    import sys

    code = (
        "import sys; sys.modules['streamlit'] = None; "
        "from repo_intel import config; print('ok')"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.stdout.strip() == "ok", out.stderr
