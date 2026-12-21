"""Lightweight keyword search (BM25) over repository files.

No embeddings or external services: it is deterministic, fast for a few
hundred files, and good at the identifier-heavy questions people ask about code.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

CHUNK_LINES = 40
CHUNK_OVERLAP = 8
MAX_CHUNK_CHARS = 2400

STOPWORDS = frozenset(
    "a an and are as at be by do does for from how i if in is it its of on or "
    "that the this to was what when where which who why with you your can "
    "about into there their them these those file files code repo repository "
    "project explain tell show me please".split()
)

_WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_CAMEL = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


@dataclass(frozen=True)
class Chunk:
    path: str
    start_line: int
    end_line: int
    text: str

    @property
    def label(self) -> str:
        return f"{self.path}:L{self.start_line}-L{self.end_line}"


def tokenize(text: str) -> list[str]:
    """Lower-case tokens; identifiers are also split (snake_case, camelCase)."""
    tokens: list[str] = []
    for word in _WORD.findall(text.replace("_", " ")):
        low = word.lower()
        tokens.append(low)
        parts = [p.lower() for p in _CAMEL.findall(word)]
        if len(parts) > 1:
            tokens.extend(parts)
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def chunk_file(path: str, content: str) -> list[Chunk]:
    """Split a file into overlapping line-based chunks with 1-based line numbers."""
    lines = content.splitlines()
    if not lines:
        return []
    chunks: list[Chunk] = []
    step = CHUNK_LINES - CHUNK_OVERLAP
    for start in range(0, len(lines), step):
        window = lines[start : start + CHUNK_LINES]
        text = "\n".join(window)[:MAX_CHUNK_CHARS]
        if text.strip():
            chunks.append(Chunk(path, start + 1, start + len(window), text))
        if start + CHUNK_LINES >= len(lines):
            break
    return chunks


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        # Path words are repeated so "routes" finds routes.py even if the text doesn't.
        self._tokens = [
            tokenize(chunk.text) + tokenize(chunk.path) * 2 for chunk in chunks
        ]
        self._tf = [Counter(tokens) for tokens in self._tokens]
        lengths = [len(tokens) for tokens in self._tokens]
        self._avg = (sum(lengths) / len(lengths)) if lengths else 0.0
        self._len = lengths
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(chunks)
        self._idf = {
            term: math.log(1 + (n - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()
        }

    @classmethod
    def from_files(cls, files: list[dict]) -> BM25Index:
        """Build an index from ``[{"path": ..., "content": ...}, ...]``."""
        chunks: list[Chunk] = []
        for item in files:
            chunks.extend(chunk_file(item.get("path", ""), item.get("content", "")))
        return cls(chunks)

    def search(self, query: str, k: int = 8) -> list[tuple[float, Chunk]]:
        terms = list(dict.fromkeys(tokenize(query)))
        if not terms or not self.chunks:
            return []
        scored = []
        for i, tf in enumerate(self._tf):
            score = 0.0
            norm = 1 - self.b + self.b * (self._len[i] / self._avg if self._avg else 1)
            for term in terms:
                freq = tf.get(term)
                if freq:
                    score += self._idf[term] * freq * (self.k1 + 1) / (freq + self.k1 * norm)
            if score > 0:
                scored.append((score, i))
        scored.sort(key=lambda pair: (-pair[0], pair[1]))
        return [(score, self.chunks[i]) for score, i in scored[:k]]
