"""End-to-end smoke tests that execute the real Streamlit script headlessly."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from repo_intel import config
from repo_intel.models import FileAnalysis, RepoMeta, RepoSnapshot, SourceFile

TIMEOUT = 30
APP = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = ["Overview", "Files", "Architecture", "Code Review", "Ask AI", "Documentation", "Settings"]


def new_app():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    return at


def sample_result():
    finding = {
        "severity": "high", "title": "<b>XSS?</b>", "line_hint": "f()",
        "explanation": "<script>alert(1)</script>", "suggested_fix": "Escape it",
        "evidence": "print('<img src=x onerror=alert(1)>')", "confidence": "high",
    }
    return {
        "meta": {"full_name": "o/r", "description": "<i>demo</i>", "language": "Python",
                 "stars": 3, "forks": 1, "open_issues": 2, "license_name": "MIT",
                 "default_branch": "main", "html_url": "https://github.com/o/r"},
        "tree": ["src/main.py", "src/core/engine.py", "tests/test_a.py", "README.md", "setup.py"],
        "indexed_files": [
            {"path": "src/util.py", "size": 20, "content": "def helper():\n    pass\n", "sha": "9"},
        ],
        "files": [
            {"path": "src/main.py", "size": 20, "content": "from src import util\nprint('hi')\n", "sha": "1"},
            {"path": "README.md", "size": 5, "content": "# hi\n", "sha": "2"},
            {"path": "setup.py", "size": 5, "content": "x=1\n", "sha": "3"},
        ],
        "analyses": {
            "src/main.py": {"summary": "Entry point.", "findings": [finding], "truncated": True,
                            "dropped_findings": 2},
            "README.md": {"summary": "Docs.", "findings": []},
        },
        "docs": "# Overview\nSome docs",
        "tree_truncated": True,
        "errors": {"setup.py": "boom", "Documentation generation": "limit"},
    }


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_with_results_and_problems(page):
    at = new_app()
    at.session_state["analysis_result"] = sample_result()
    at.session_state["active_repo"] = "o/r"
    at.session_state["selected_file"] = "src/main.py"
    at.session_state["active_page"] = page
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    if page == "Settings":
        assert any("Items that failed" in m.value for m in at.markdown)


def test_files_page_shows_truncation_and_error_notices():
    at = new_app()
    at.session_state["analysis_result"] = sample_result()
    at.session_state["active_repo"] = "o/r"
    at.session_state["selected_file"] = "src/main.py"
    at.session_state["active_page"] = "Files"
    at.run()
    assert any("only its first part" in c.value for c in at.caption)
    at.selectbox[0].select("setup.py").run()
    assert any("could not be analysed" in w.value for w in at.warning)


def test_empty_workspace_renders():
    at = new_app().run()
    assert not at.exception


def test_password_gate_blocks_and_unlocks(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)  # skip the anti-guessing delay
    monkeypatch.setattr(config, "APP_PASSWORD", "s3cret")
    at = new_app().run()
    assert not at.exception
    assert at.text_input[0].label == "Password"
    assert not at.session_state["authenticated"]

    at.text_input[0].input("wrong")
    at.button[0].click().run()
    assert any("Incorrect" in e.value for e in at.error)
    assert not at.session_state["authenticated"]

    at.text_input[0].input("s3cret")
    at.button[0].click().run()
    assert at.session_state["authenticated"] is True


class FakeGitHub:
    private = False
    last_files = None

    last_ref = None
    last_pins = None

    def get_repo(self, name, ref=None):
        FakeGitHub.last_ref = ref
        return RepoMeta(full_name=name, language="Python", private=FakeGitHub.private)

    def fetch_sources(self, meta, max_files, pinned=None):
        FakeGitHub.last_files = max_files
        FakeGitHub.last_pins = pinned
        files = [SourceFile(path="a.py", size=9, content="x = 1\n", sha="a"),
                 SourceFile(path="b.py", size=9, content="y = 2\n", sha="b")]
        extra = [SourceFile(path="util.py", size=9, content="def helper():\n    pass\n", sha="u")]
        return RepoSnapshot(tree=["a.py", "b.py", "util.py"], files=files,
                            indexed_files=extra, errors={"c.py": "fetch failed"})


class FakeAnalyzer:
    def __init__(self, *a, **k):
        pass

    def analyze_files(self, files, on_progress=None):
        for i, f in enumerate(files):
            on_progress and on_progress(i, len(files), f.path)
        return {"a.py": FileAnalysis(summary="A")}, {"b.py": "model failed"}

    def document(self, meta, tree, summaries):
        return "# Docs"


def submit_repo(at, text="o/r"):
    at.text_input[0].input(text)
    next(b for b in at.button if "Analyse" in b.label).click()
    return at.run()


@pytest.fixture
def patched(monkeypatch):
    monkeypatch.setattr("repo_intel.github_client.GitHubClient", lambda *a, **k: FakeGitHub())
    monkeypatch.setattr("repo_intel.analyzer.RepoAnalyzer", FakeAnalyzer)
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    FakeGitHub.private = False


def test_full_github_flow_keeps_partial_results(patched):
    at = submit_repo(new_app().run())
    assert not at.exception, [e.value for e in at.exception]
    result = at.session_state["analysis_result"]
    assert set(result["analyses"]) == {"a.py"}
    assert result["errors"] == {"c.py": "fetch failed", "b.py": "model failed"}
    assert [f["path"] for f in result["files"]] == ["a.py", "b.py"]
    assert at.session_state["selected_file"] == "a.py"  # first *analysed* file
    assert at.session_state["active_page"] == "Overview"


def test_private_repo_refused_unless_enabled(patched, monkeypatch):
    FakeGitHub.private = True
    monkeypatch.setattr(config, "ALLOW_PRIVATE_REPOS", False)
    at = submit_repo(new_app().run())
    assert any("private" in e.value.lower() for e in at.error)
    assert at.session_state["analysis_result"] is None

    monkeypatch.setattr(config, "ALLOW_PRIVATE_REPOS", True)
    at = submit_repo(new_app().run())
    assert at.session_state["analysis_result"] is not None


def test_hourly_analysis_limit_enforced(patched, monkeypatch):
    from repo_intel.ratelimit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter(1)
    monkeypatch.setattr("streamlit.cache_resource", lambda f=None, **k: (lambda: {"analysis": limiter, "question": limiter}) if f else (lambda g: g))
    at = submit_repo(new_app().run())
    at = submit_repo(new_app().run())
    assert any("hourly limit" in e.value for e in at.error)


def test_invalid_repo_input_shows_friendly_error(patched):
    at = submit_repo(new_app().run(), "not a repo")
    assert any("owner/repository" in e.value or "owner/name" in e.value for e in at.error)


def test_missing_api_key_message(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    at = submit_repo(new_app().run())
    assert any("GROQ_API_KEY" in e.value for e in at.error)


def test_ask_ai_failure_keeps_error_visible_and_history_clean(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model down")

    monkeypatch.setattr("repo_intel.chat.ask_repository", boom)
    at = new_app()
    at.session_state["analysis_result"] = sample_result()
    at.session_state["active_repo"] = "o/r"
    at.session_state["active_page"] = "Ask AI"
    at.run()
    at.chat_input[0].set_value("What does this do?").run()
    assert any("Unable to answer: model down" in e.value for e in at.error)  # not wiped by rerun
    assert at.session_state["chat_history"] == []


def test_ask_ai_success_appends_both_messages(monkeypatch):
    monkeypatch.setattr("repo_intel.chat.ask_repository", lambda *a, **k: "It is a demo.")
    at = new_app()
    at.session_state["analysis_result"] = sample_result()
    at.session_state["active_repo"] = "o/r"
    at.session_state["active_page"] = "Ask AI"
    at.run()
    at.chat_input[0].set_value("What does this do?").run()
    assert [m["role"] for m in at.session_state["chat_history"]] == ["user", "assistant"]


# --------------------------------------------------------------- readability
def _luminance(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(a, b):
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_theme_is_pinned_to_light_so_native_widgets_cannot_go_dark():
    import tomllib

    config_toml = Path(APP).parent / ".streamlit" / "config.toml"
    theme = tomllib.loads(config_toml.read_text())["theme"]
    assert theme["base"] == "light"
    assert _contrast(theme["textColor"], theme["backgroundColor"]) >= 7
    assert _contrast(theme["textColor"], theme["secondaryBackgroundColor"]) >= 7


def test_palette_text_colors_meet_wcag_aa_on_every_background():
    import ast
    import re

    source = Path(APP).read_text(encoding="utf-8")
    palette = ast.literal_eval(re.search(r"^C = (\{.*?\n\})", source, re.S | re.M).group(1))
    backgrounds = [palette[k] for k in ("bg", "surface", "surface2")] + ["#EDF7FC", "#F8FAFD", "#EAF0F6"]
    for name in ("text", "muted", "accent", "good", "warn", "bad"):
        for bg in backgrounds:
            assert _contrast(palette[name], bg) >= 4.5, (name, bg)
    gradients = re.findall(r"background:linear-gradient\(1[0-9]+deg,(#[0-9A-Fa-f]{6}),(#[0-9A-Fa-f]{6})\)", source)
    assert len(gradients) >= 2
    for gradient_stop in gradients:
        for stop in gradient_stop:
            assert _contrast("#FFFFFF", stop) >= 4.5, stop  # white button text


# ------------------------------------------------------------ new features
def page(name):
    at = new_app()
    at.session_state["analysis_result"] = sample_result()
    at.session_state["active_repo"] = "o/r"
    at.session_state["selected_file"] = "src/main.py"
    at.session_state["active_page"] = name
    return at.run()


def all_markdown(at):
    return "\n".join(m.value for m in at.markdown)


def test_findings_show_escaped_verified_evidence_and_confidence():
    for name in ("Code Review", "Files"):
        at = page(name)
        assert not at.exception
        text = all_markdown(at)
        assert 'class="evidence"' in text
        assert "&lt;img src=x onerror=alert(1)&gt;" in text   # escaped, never raw HTML
        assert "<img src=x" not in text
        assert "high confidence" in text


def test_discarded_findings_are_reported():
    assert any("discarded" in c.value for c in page("Code Review").caption)
    assert any("discarded" in c.value for c in page("Files").caption)


def test_architecture_page_draws_the_import_graph():
    at = page("Architecture")
    assert not at.exception
    text = all_markdown(at)
    assert "04 / IMPORT GRAPH" in text and "05 / COMPONENT EXPLORER" in text
    assert any("src/util.py" in c.value for c in at.code)         # most depended-on module
    assert not at.get("graphviz_chart"), "architecture page should not render a dependency graph"


def test_coverage_panel_mentions_extra_searchable_files():
    assert any("1 extra downloaded file" in c.value for c in page("Architecture").caption)


def test_switching_source_shows_uploader_without_submitting(patched):
    at = new_app().run()
    assert [t.label for t in at.text_input][:1] == ["GitHub repository"]
    at.radio[0].set_value("Upload ZIP").run()
    assert not any(t.label == "GitHub repository" for t in at.text_input)


def test_ref_and_pinned_files_reach_the_client(patched):
    at = new_app().run()
    at.text_input[0].input("o/r")
    next(t for t in at.text_input if t.label.startswith("Branch")).input("release/1.0")
    next(t for t in at.text_area if t.label.startswith("Always")).input("src/core.py\n../evil.py\n./README.md")
    next(b for b in at.button if "Analyse" in b.label).click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert FakeGitHub.last_ref == "release/1.0"
    assert FakeGitHub.last_pins == ["src/core.py", "README.md"]
    assert [f["path"] for f in at.session_state["analysis_result"]["indexed_files"]] == ["util.py"]


def test_ollama_provider_needs_no_api_key(patched, monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    at = submit_repo(new_app().run())
    assert not at.exception and at.session_state["analysis_result"] is not None
