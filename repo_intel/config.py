
"""Central configuration for Repo Intel."""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

GITHUB_API = "https://api.github.com"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

MAX_FILE_BYTES = int(os.getenv("MAX_FILE_BYTES", "60000"))
MAX_PROMPT_CHARS = int(os.getenv("MAX_PROMPT_CHARS", "12000"))

CACHE_DIR = Path(os.getenv("REPO_INTEL_CACHE", ".repo_intel_cache"))
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "604800"))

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
