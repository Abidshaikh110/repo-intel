"""Import-based dependency graph for Python and JavaScript/TypeScript.

Only edges between files we actually hold are drawn (analysed + indexed
files). Other languages are not parsed and simply appear without edges.
"""

from __future__ import annotations

import ast
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath

PY_EXT = {".py"}
JS_EXT = {".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte"}
JS_RESOLVE_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".vue", ".svelte", "")
STDLIB = getattr(sys, "stdlib_module_names", frozenset())

_JS_IMPORT = re.compile(
    r"""(?:import\s+(?:[^'"]*?\s+from\s+)?|export\s+[^'"]*?\s+from\s+|
         require\(\s*|import\(\s*)['"]([^'"]+)['"]""",
    re.VERBOSE,
)


@dataclass
class DependencyGraph:
    nodes: set[str] = field(default_factory=set)
    edges: set[tuple[str, str]] = field(default_factory=set)
    external: Counter = field(default_factory=Counter)

    def fan_in(self) -> Counter:
        return Counter(target for _, target in self.edges)

    def fan_out(self) -> Counter:
        return Counter(source for source, _ in self.edges)


# ------------------------------------------------------------------ parsing
def _python_imports(content: str) -> list[tuple[int, str, list[str]]]:
    """Return ``(level, module, imported_names)`` for each import statement."""
    found: list[tuple[int, str, list[str]]] = []
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError):
        return found
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((0, alias.name, []))
        elif isinstance(node, ast.ImportFrom):
            found.append((node.level, node.module or "", [a.name for a in node.names]))
    return found


def _resolve_python(
    level: int, module: str, names: list[str], source: str, known: set[str]
) -> list[str]:
    parts = [p for p in module.split(".") if p]
    if level:
        base = PurePosixPath(source).parent.parts
        base = base[: max(0, len(base) - (level - 1))]
        prefix = list(base) + parts
    else:
        prefix = parts

    def find(path_parts: list[str]) -> str | None:
        if not path_parts:
            return None
        joined = "/".join(path_parts)
        for candidate in (f"{joined}.py", f"{joined}/__init__.py"):
            if candidate in known:
                return candidate
            # src/ layouts and nested packages: match on path suffix
            for k in known:
                if k.endswith("/" + candidate):
                    return k
        return None

    targets = []
    for name in names:  # `from pkg import module`
        hit = find(prefix + [name])
        if hit:
            targets.append(hit)
    if not targets:
        hit = find(prefix)
        if hit:
            targets.append(hit)
    return targets


def _resolve_js(spec: str, source: str, known: set[str]) -> str | None:
    if not spec.startswith("."):
        return None
    base = PurePosixPath(source).parent
    raw = PurePosixPath(*_normalise_parts((*base.parts, *spec.split("/"))))
    for suffix in JS_RESOLVE_SUFFIXES:
        for candidate in (f"{raw}{suffix}", f"{raw}/index{suffix}" if suffix else None):
            if candidate and candidate in known:
                return candidate
    return None


def _normalise_parts(parts) -> list[str]:
    out: list[str] = []
    for part in parts:
        if part in ("", "."):
            continue
        if part == "..":
            if out:
                out.pop()
        else:
            out.append(part)
    return out


def _js_package(spec: str) -> str:
    if spec.startswith("@"):
        return "/".join(spec.split("/")[:2])
    return spec.split("/")[0]


def build_graph(files: dict[str, str]) -> DependencyGraph:
    """Build the graph from ``{path: content}``."""
    graph = DependencyGraph(nodes=set(files))
    known = set(files)

    for path, content in files.items():
        suffix = PurePosixPath(path).suffix.lower()
        if suffix in PY_EXT:
            for level, module, names in _python_imports(content):
                targets = _resolve_python(level, module, names, path, known)
                for target in targets:
                    if target != path:
                        graph.edges.add((path, target))
                if not targets and not level and module:
                    top = module.split(".")[0]
                    if top and top not in STDLIB:
                        graph.external[top] += 1
        elif suffix in JS_EXT:
            for spec in _JS_IMPORT.findall(content):
                target = _resolve_js(spec, path, known)
                if target and target != path:
                    graph.edges.add((path, target))
                elif not spec.startswith(".") and not spec.startswith(("node:", "/")):
                    graph.external[_js_package(spec)] += 1
    return graph


# ---------------------------------------------------------------- rendering
def _dot_label(path: str) -> str:
    parts = PurePosixPath(path).parts
    short = "/".join(parts[-2:]) if len(parts) > 1 else path
    return short.replace("\\", "/").replace('"', "'")


def to_dot(graph: DependencyGraph, max_nodes: int = 40) -> str:
    """Graphviz DOT for the most connected files (empty string if no edges)."""
    if not graph.edges:
        return ""
    degree = graph.fan_in() + graph.fan_out()
    chosen = {p for p, _ in sorted(degree.items(), key=lambda kv: (-kv[1], kv[0]))[:max_nodes]}
    fan_in = graph.fan_in()
    ids = {path: f"n{i}" for i, path in enumerate(sorted(chosen))}
    lines = [
        "digraph Dependencies {",
        'graph [bgcolor="transparent", rankdir="LR", nodesep="0.3", ranksep="0.8"];',
        'node [shape="box", style="rounded,filled", fontname="Arial", fontsize="11", '
        'color="#DCE6F0", fillcolor="#FFFFFF", fontcolor="#142638", margin="0.15,0.1"];',
        'edge [color="#8AA8CC", penwidth="1.2", arrowsize="0.7"];',
    ]
    for path, node_id in ids.items():
        heavy = fan_in.get(path, 0) >= 3
        fill = "#EAF4FB" if heavy else "#FFFFFF"
        lines.append(f'{node_id} [label="{_dot_label(path)}", fillcolor="{fill}"];')
    for source, target in sorted(graph.edges):
        if source in ids and target in ids:
            lines.append(f"{ids[source]} -> {ids[target]};")
    lines.append("}")
    return "\n".join(lines)
