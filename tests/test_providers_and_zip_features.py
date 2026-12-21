import io
import zipfile

import pytest

from repo_intel import config, llm
from repo_intel.chat import build_context
from repo_intel.selection import Candidate, normalize_pins, rank_candidates
from repo_intel.ziprepo import read_zip_repository


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


# ------------------------------------------------------------------ pins
def test_normalize_pins():
    assert normalize_pins("  ./src/a.py \n\nsrc\\b.py\n../evil.py\nsrc/a.py\n/lib/c.py/") == [
        "src/a.py", "src/b.py", "lib/c.py"]
    assert normalize_pins(".github/ci.yml\n./.hidden/x.py\n../evil.py") == [".github/ci.yml", ".hidden/x.py"]
    assert normalize_pins("") == [] and normalize_pins(None) == []
    assert len(normalize_pins([f"f{i}.py" for i in range(50)])) == 20


def test_pins_override_ranking_in_order_given():
    items = [Candidate("src/main.py", 5000), Candidate("docs/x.md", 300), Candidate("util.py", 900)]
    order = [c.path for c in rank_candidates(items, pinned=["docs/x.md", "util.py"])]
    assert order == ["docs/x.md", "util.py", "src/main.py"]
    assert [c.path for c in rank_candidates(items, pinned=["DOCS/X.MD"])][0] == "docs/x.md"


def test_zip_pins_and_missing_pins():
    entries = {f"p/src/f{i}.py": "x = 1\n" * 30 for i in range(5)}
    entries["p/notes.md"] = "# notes\n" * 30
    _, snap = read_zip_repository(make_zip(entries), "p.zip", 2, pinned=["notes.md", "ghost.py"])
    assert snap.files[0].path == "notes.md"
    assert "ghost.py" in snap.errors


def test_zip_extra_files_go_to_the_index_not_the_analysis_list():
    entries = {f"p/src/f{i}.py": "x = 1\n" * 30 for i in range(6)}
    _, snap = read_zip_repository(make_zip(entries), "p.zip", 2)
    assert len(snap.files) == 2 and len(snap.indexed_files) == 4
    assert not {f.path for f in snap.files} & {f.path for f in snap.indexed_files}


def test_zip_index_limit_respected(monkeypatch):
    monkeypatch.setattr(config, "ZIP_INDEX_LIMIT", 3)
    entries = {f"p/src/f{i}.py": "x = 1\n" * 30 for i in range(20)}
    _, snap = read_zip_repository(make_zip(entries), "p.zip", 2)
    assert len(snap.indexed_files) == 3


# ------------------------------------------------- chat retrieval context
RESULT = {
    "meta": {"full_name": "o/r", "description": "d", "language": "Python"},
    "tree": ["auth.py", "db.py", "misc.py"],
    "analyses": {"auth.py": {"summary": "Handles login."}},
    "files": [{"path": "auth.py", "content": "def check_password(user):\n    return True\n"}],
    "indexed_files": [
        {"path": "db.py", "content": "def connect_database(url):\n    return engine(url)\n"},
        {"path": "misc.py", "content": "def unrelated():\n    pass\n"},
    ],
    "docs": "",
}


def test_question_finds_code_in_files_that_were_never_ai_analysed():
    ctx = build_context(RESULT, question="how does the database connection work")
    assert "--- db.py:L1-L2 ---" in ctx and "connect_database" in ctx
    assert "FILE TREE" in ctx and "misc.py" in ctx           # tree lists everything


def test_retrieval_respects_budget_and_falls_back_when_nothing_matches():
    ctx = build_context(RESULT, question="zzzz qqqq", budget=2000)
    assert "def check_password" in ctx                       # fallback: analysed files
    long = {**RESULT, "indexed_files": [
        {"path": f"m{i}.py", "content": "database " * 300} for i in range(10)]}
    ctx = build_context(long, question="database", budget=3000)
    assert ctx.count("database") < 3000 // 9 + 40


def test_focus_file_beats_retrieval():
    ctx = build_context(RESULT, focus_file="auth.py", question="database connection")
    assert "check_password" in ctx and "connect_database" not in ctx


# ----------------------------------------------------------- LLM providers
def test_ollama_provider_needs_no_key_and_uses_local_settings(monkeypatch):
    pytest.importorskip("langchain_ollama")
    monkeypatch.setattr(config, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(config, "OLLAMA_MODEL", "qwen2.5-coder")
    monkeypatch.setattr(config, "OLLAMA_BASE_URL", "http://localhost:9999")
    assert config.llm_problem() == "" and config.active_model() == "qwen2.5-coder"
    model = llm.build_llm()
    assert model.model == "qwen2.5-coder" and model.base_url == "http://localhost:9999"


def test_provider_validation_messages(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    assert "GROQ_API_KEY" in config.llm_problem()
    monkeypatch.setattr(config, "GROQ_API_KEY", "k")
    assert config.llm_problem() == "" and config.active_model() == config.GROQ_MODEL
    monkeypatch.setattr(config, "LLM_PROVIDER", "nonsense")
    assert "Unknown LLM_PROVIDER" in config.llm_problem()


def test_missing_ollama_package_gives_install_hint(monkeypatch):
    import builtins

    monkeypatch.setattr(config, "LLM_PROVIDER", "ollama")
    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name.startswith("langchain_ollama"):
            raise ImportError(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(ValueError, match="requirements-ollama"):
        llm.build_llm()
