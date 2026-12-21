"""CLI entry point: python main.py owner/repo --max-files 12 --out report"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from repo_intel.analyzer import RepoAnalyzer
from repo_intel.github_client import GitHubClient, GitHubError, parse_repo_reference
from repo_intel.llm import LLMError

SEV_ORDER = {"high": 0, "medium": 1, "low": 2}


def run_analysis(repo_name: str, max_files: int = 12, out_dir: str = "report") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    gh = GitHubClient()
    meta = gh.get_repo(parse_repo_reference(repo_name))
    snapshot = gh.fetch_sources(meta, max_files)
    if not snapshot.files:
        raise GitHubError("No supported source files could be retrieved.")

    ai = RepoAnalyzer()
    analyses, analysis_errors = ai.analyze_files(
        snapshot.files,
        lambda done, total, path: print(f"[{done + 1}/{total}] Analysing {path}")
        if path
        else None,
    )
    errors = {**snapshot.errors, **analysis_errors}

    summaries = {path: item.summary for path, item in analyses.items()}
    try:
        docs = ai.document(meta, snapshot.tree, summaries)
    except LLMError as exc:
        docs = f"# Documentation unavailable\n\n{exc}\n"
        errors["Documentation generation"] = str(exc)

    bugs = {
        path: sorted(item.findings, key=lambda x: SEV_ORDER[x.severity])
        for path, item in analyses.items()
        if item.findings
    }

    (out / "DOCUMENTATION.md").write_text(docs, encoding="utf-8")

    lines = [
        f"# Potential issues in {meta.full_name}\n",
        "> AI-generated review: verify every finding manually.\n",
    ]
    for path, items in bugs.items():
        lines.append(f"## `{path}`")
        for bug in items:
            lines.append(
                f"- **[{bug.severity.upper()}] {bug.title}** ({bug.line_hint})\n"
                f"  - Why: {bug.explanation}\n  - Fix: {bug.suggested_fix}"
            )
    if not bugs:
        lines.append(
            "No significant issues were flagged in the analysed files. "
            "This is not proof that the repository is bug-free."
        )
    if errors:
        lines.append("\n## Not processed")
        lines.extend(f"- `{path}`: {message}" for path, message in errors.items())
    (out / "BUGS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    report = {
        "repo": meta.model_dump(),
        "selected_files": [f.path for f in snapshot.files],
        "tree_truncated": snapshot.truncated,
        "summaries": summaries,
        "bugs": {p: [b.model_dump() for b in values] for p, values in bugs.items()},
        "errors": errors,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="GitHub Repository Intelligence Platform")
    parser.add_argument("repo", help="owner/name or GitHub URL, e.g. psf/requests")
    parser.add_argument("--max-files", type=int, default=12,
                        help="number of source files to analyse (1-50)")
    parser.add_argument("--out", default="report", help="output directory")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        report = run_analysis(args.repo, args.max_files, args.out)
    except GitHubError as exc:
        raise SystemExit(f"GitHub error: {exc}") from exc
    except (LLMError, ValueError) as exc:
        raise SystemExit(f"Analysis failed: {exc}") from exc
    except KeyboardInterrupt:
        raise SystemExit("Cancelled.") from None

    problems = len(report["errors"])
    suffix = f" ({problems} item(s) could not be processed; see BUGS.md)" if problems else ""
    print(f"\nDone. Reports written to {args.out}/{suffix}")


if __name__ == "__main__":
    main()
