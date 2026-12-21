"""Central configuration for Repo Intel.

Settings are read from environment variables (``.env`` is loaded automatically)
and, when running inside Streamlit, from Streamlit secrets. This module does
not require Streamlit, so the CLI and tests work without the UI installed.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _streamlit_secret(name: str) -> str | None:
    """Return a Streamlit secret if Streamlit is available and has one."""
    try:
        import streamlit as st

        value = st.secrets.get(name)
    except Exception:  # no Streamlit, no secrets file, or no script context
        return None
    return None if value in (None, "") else str(value)


def get_setting(name: str, default: str = "") -> str:
    """Read an environment variable first, then Streamlit secrets."""
    value = os.getenv(name)
    if value:
        return value
    secret = _streamlit_secret(name)
    return secret if secret is not None else default


def _int_setting(name: str, default: int, minimum: int = 0) -> int:
    """Read an integer setting; fall back to *default* on bad input."""
    raw = get_setting(name, str(default))
    try:
        return max(minimum, int(str(raw).strip()))
    except (TypeError, ValueError):
        return default


def _bool_setting(name: str, default: bool = False) -> bool:
    raw = get_setting(name, "true" if default else "false")
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


# --- External services -------------------------------------------------------
GITHUB_API = "https://api.github.com"
GITHUB_TOKEN = get_setting("GITHUB_TOKEN")

# "groq" (hosted) or "ollama" (local models; code never leaves your machine).
LLM_PROVIDER = get_setting("LLM_PROVIDER", "groq").strip().lower()

GROQ_MODEL = get_setting("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_API_KEY = get_setting("GROQ_API_KEY")

OLLAMA_BASE_URL = get_setting("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = get_setting("OLLAMA_MODEL", "llama3.1")

# --- Analysis limits ---------------------------------------------------------
MAX_FILE_BYTES = _int_setting("MAX_FILE_BYTES", 60000, minimum=1)
MAX_PROMPT_CHARS = _int_setting("MAX_PROMPT_CHARS", 12000, minimum=500)
CHAT_CONTEXT_CHARS = _int_setting("CHAT_CONTEXT_CHARS", 16000, minimum=2000)

# Extra files that are downloaded only to power Ask AI search (not analysed).
INDEX_EXTRA_FILES = _int_setting("INDEX_EXTRA_FILES", 30)
ZIP_INDEX_LIMIT = _int_setting("ZIP_INDEX_LIMIT", 200)

# --- Cache -------------------------------------------------------------------
CACHE_DIR = Path(get_setting("REPO_INTEL_CACHE", ".repo_intel_cache"))
# 0 disables the on-disk cache entirely (recommended for private code on
# shared servers).
CACHE_TTL_SECONDS = _int_setting("CACHE_TTL_SECONDS", 604800)

# --- ZIP uploads -------------------------------------------------------------
MAX_ZIP_MB = _int_setting("MAX_ZIP_MB", 50, minimum=1)
MAX_ZIP_ENTRIES = _int_setting("MAX_ZIP_ENTRIES", 200000, minimum=1)
MAX_ZIP_CANDIDATES = _int_setting("MAX_ZIP_CANDIDATES", 20000, minimum=1)

# --- Deployment safety -------------------------------------------------------
# Set APP_PASSWORD to require a password before the app can be used.
APP_PASSWORD = get_setting("APP_PASSWORD")
# Refuse private repositories unless explicitly enabled. This stops visitors of
# a shared deployment from reading private repos through *your* GitHub token.
ALLOW_PRIVATE_REPOS = _bool_setting("ALLOW_PRIVATE_REPOS", False)
# Process-wide limits per rolling hour (0 disables a limit).
ANALYSES_PER_HOUR = _int_setting("ANALYSES_PER_HOUR", 30)
QUESTIONS_PER_HOUR = _int_setting("QUESTIONS_PER_HOUR", 120)

CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".rb",
    ".php", ".cs", ".cpp", ".c", ".h", ".hpp", ".kt", ".swift", ".sh",
    ".html", ".css", ".scss", ".json", ".yaml", ".yml", ".md", ".sql",
    ".toml", ".xml", ".vue", ".svelte", ".ipynb",
}

SKIP_PARTS = {
    "node_modules", "vendor", "dist", "build", ".git", "__pycache__",
    ".venv", "venv", ".next", "coverage", "site-packages",
    ".repo_intel_cache", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".idea", ".vscode", "__macosx", "bower_components", ".gradle",
    "target",
}


def active_model() -> str:
    """Model name for the configured provider."""
    return OLLAMA_MODEL if LLM_PROVIDER == "ollama" else GROQ_MODEL



def llm_problem() -> str:
    """Empty string when the configured LLM provider is configured."""
    if LLM_PROVIDER == "ollama":
        return ""

    if LLM_PROVIDER != "groq":
        return f"Unknown LLM_PROVIDER '{LLM_PROVIDER}'. Use 'groq' or 'ollama'."

    if not GROQ_API_KEY or not GROQ_API_KEY.strip():
        return (
            "GROQ_API_KEY is missing. Add it to Streamlit Cloud → "
            "Settings → Secrets, or to your local .env file."
        )

    return ""
