
"""Central configuration for Repo Intel."""

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

load_dotenv()


def get_setting(name, default=""):
    """Read environment variables first, then Streamlit Secrets."""
    value = os.getenv(name)

    if value:
        return value

    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


GITHUB_API = "https://api.github.com"
GITHUB_TOKEN = get_setting("GITHUB_TOKEN")

GROQ_MODEL = get_setting("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_API_KEY = get_setting("GROQ_API_KEY")

MAX_FILE_BYTES = int(get_setting("MAX_FILE_BYTES", "60000"))
MAX_PROMPT_CHARS = int(get_setting("MAX_PROMPT_CHARS", "12000"))
CACHE_DIR = Path(get_setting("REPO_INTEL_CACHE", ".repo_intel_cache"))
CACHE_TTL_SECONDS = int(get_setting("CACHE_TTL_SECONDS", "604800"))

CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".rb",
    ".php", ".cs", ".cpp", ".c", ".h", ".hpp", ".kt", ".swift", ".sh",
    ".html", ".css", ".scss", ".json", ".yaml", ".yml", ".md", ".sql",
    ".toml", ".xml", ".vue", ".svelte", ".ipynb",
}

SKIP_PARTS = {
    "node_modules", "vendor", "dist", "build", ".git", "__pycache__",
    ".venv", "venv", ".next", "coverage", "site-packages",
}
