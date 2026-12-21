"""Pure helpers for summarising a repository (no UI, no network)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from pathlib import PurePosixPath

# Extensions that identify the *programming* language of a project. Docs and
# data files (.md, .json, .yml ...) never decide the primary language.
LANGUAGE_NAMES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".java": "Java", ".go": "Go",
    ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".cpp": "C++",
    ".c": "C", ".h": "C/C++", ".hpp": "C++", ".kt": "Kotlin",
    ".swift": "Swift", ".sh": "Shell", ".sql": "SQL", ".vue": "Vue",
    ".svelte": "Svelte",
}

# Friendlier labels used in file-type breakdowns (includes non-language files).
DISPLAY_LABELS = {
    **LANGUAGE_NAMES,
    ".jsx": "React", ".tsx": "React/TS", ".html": "HTML", ".css": "CSS",
    ".scss": "SCSS", ".json": "JSON", ".md": "Markdown", ".yml": "YAML",
    ".yaml": "YAML", ".toml": "TOML", ".xml": "XML", ".ipynb": "Notebook",
}


def detect_primary_language(paths: Iterable[str]) -> str:
    """Most common programming language among *paths*, or ``unknown``."""
    counts = Counter(
        LANGUAGE_NAMES[suffix]
        for suffix in (PurePosixPath(p).suffix.lower() for p in paths)
        if suffix in LANGUAGE_NAMES
    )
    return counts.most_common(1)[0][0] if counts else "unknown"


def language_counts(paths: Iterable[str]) -> dict[str, int]:
    """File counts per display label, e.g. ``{"Python": 4, "Markdown": 2}``."""
    counts: Counter[str] = Counter()
    for path in paths:
        suffix = PurePosixPath(path).suffix.lower()
        label = DISPLAY_LABELS.get(suffix, suffix[1:].upper() if suffix else "Other")
        counts[label] += 1
    return dict(counts)
