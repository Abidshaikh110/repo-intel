"""Decide which files are worth analysing, and in which order.

Used by both the GitHub client and the ZIP reader so that the same repository
yields the same file selection regardless of how it was provided.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from . import config

# Files that are generated, vendored, or otherwise not worth an AI review.
LOCKFILE_NAMES = {
    "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml",
    "composer.lock", "pipfile.lock", "poetry.lock", "cargo.lock",
    "yarn.lock", "gemfile.lock", "bun.lock", "uv.lock",
}
GENERATED_SUFFIXES = (".min.js", ".min.css", ".map", ".snap", ".lock")
GENERATED_MARKERS = (".generated.", "_pb2.py", "_pb2_grpc.py", ".bundle.")

PROGRAMMING_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".rb",
    ".php", ".cs", ".cpp", ".c", ".h", ".hpp", ".kt", ".swift", ".sh",
    ".sql", ".vue", ".svelte",
}
MARKUP_EXTENSIONS = {".html", ".css", ".scss"}
DOC_EXTENSIONS = {".md"}
DATA_EXTENSIONS = {".json", ".yaml", ".yml", ".toml", ".xml", ".ipynb"}

MANIFEST_NAMES = {
    "package.json", "pyproject.toml", "cargo.toml", "composer.json",
    "tsconfig.json", "docker-compose.yml", "docker-compose.yaml",
}
README_NAMES = {"readme.md"}
ENTRYPOINT_STEMS = {
    "main", "app", "index", "__main__", "server", "cli", "manage",
    "wsgi", "asgi", "run", "start", "program",
}
TEST_MARKERS = {"test", "tests", "__tests__", "spec", "specs"}
# Code that lives here is rarely the heart of a project.
PERIPHERAL_DIRS = {
    "docs", "doc", "examples", "example", "samples", "sample", "scripts",
    "benchmarks", "benchmark", "tools", "contrib", "fixtures", "demo",
    "demos", "migrations",
}
TINY_FILE_BYTES = 64


@dataclass(frozen=True)
class Candidate:
    path: str
    size: int
    sha: str = ""


def is_generated(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    return (
        name in LOCKFILE_NAMES
        or name.endswith(GENERATED_SUFFIXES)
        or any(marker in name for marker in GENERATED_MARKERS)
    )


def is_candidate(path: str, size: int) -> bool:
    """True when *path* is a supported, non-generated, non-empty source file."""
    pure = PurePosixPath(path)
    if not pure.parts or pure.is_absolute() or ".." in pure.parts:
        return False
    if pure.suffix.lower() not in config.CODE_EXTENSIONS:
        return False
    if {part.lower() for part in pure.parts[:-1]} & config.SKIP_PARTS:
        return False
    if is_generated(path):
        return False
    return 0 < size <= config.MAX_FILE_BYTES


def _is_test(pure: PurePosixPath) -> bool:
    stem = pure.stem.lower()
    in_test_dir = any(p.lower() in TEST_MARKERS for p in pure.parts[:-1])
    return (
        in_test_dir
        or stem.startswith("test_")
        or stem.endswith(("_test", ".test", ".spec", "_spec"))
    )


def _is_peripheral(pure: PurePosixPath) -> bool:
    return any(p.lower() in PERIPHERAL_DIRS for p in pure.parts[:-1])


def _tier(pure: PurePosixPath, size: int) -> int:
    """Lower is more valuable. Order: source, manifests/README, tests,
    markup, docs, data; tiny files last."""
    suffix = pure.suffix.lower()
    name = pure.name.lower()
    if size < TINY_FILE_BYTES:
        return 6
    if suffix in PROGRAMMING_EXTENSIONS:
        return 2 if _is_test(pure) or _is_peripheral(pure) else 0
    if name in MANIFEST_NAMES or (name in README_NAMES and len(pure.parts) == 1):
        return 1
    if suffix in MARKUP_EXTENSIONS:
        return 3
    if suffix in DOC_EXTENSIONS:
        return 4
    return 5  # data / config


def normalize_pins(text: str | list[str] | None, limit: int = 20) -> list[str]:
    """Parse user-supplied "always include" paths (one per line or a list)."""
    if not text:
        return []
    lines = text.splitlines() if isinstance(text, str) else list(text)
    pins: list[str] = []
    for line in lines:
        path = line.strip().replace("\\", "/")
        while path.startswith("./"):
            path = path[2:]
        path = path.strip("/")
        if path and ".." not in path.split("/") and path not in pins:
            pins.append(path)
    return pins[:limit]


def rank_candidates(
    items: list[Candidate], pinned: list[str] | None = None
) -> list[Candidate]:
    """Return *items* ordered from most to least worth analysing.

    Paths in *pinned* (exact match, case-insensitive) always come first, in the
    order given.

    Deterministic: ties are broken by path. Sizes above the prompt clip limit
    are treated equally, because the extra bytes are never sent to the model.
    """
    clip = min(config.MAX_PROMPT_CHARS, 8000)

    pin_order = {p.lower(): i for i, p in enumerate(pinned or [])}

    def key(item: Candidate):
        pure = PurePosixPath(item.path)
        entry = 0 if pure.stem.lower() in ENTRYPOINT_STEMS else 1
        return (
            pin_order.get(item.path.lower(), len(pin_order)),
            _tier(pure, item.size),
            entry,
            -min(item.size, clip),
            len(pure.parts),
            item.path.lower(),
        )

    return sorted(items, key=key)
