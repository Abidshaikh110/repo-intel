"""CLI entry point: python main.py owner/repo --max-files 12 --out report"""
import argparse
import json
from pathlib import Path

from repo_intel.analyzer import RepoAnalyzer
from repo_intel.github_client import GitHubClient, GitHubError

SEV_ORDER = {"high": 0, "medium": 1, "low": 2}


def run_analysis(repo_name: str, max_files: int = 12, out_dir: str = "report") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    gh = GitHubClient()
    meta = gh.get_repo(repo_name)
    tree, files, truncated = gh.fetch_sources(meta, max_files)
    ai = RepoAnalyzer()
    analyses = {}
    for index, source in enumerate(files, 1):
        print(f"[{index}/{len(files)}] Analysing {source.path}")
        analyses[source.path] = ai.analyze_file(source)
    summaries = {path: item.summary for path, item in analyses.items()}
    docs = ai.document(meta, tree, summaries)
    bugs = {path: sorted(item.findings, key=lambda x: SEV_ORDER[x.severity])
            for path, item in analyses.items() if item.findings}
    (out / "DOCUMENTATION.md").write_text(docs, encoding="utf-8")
    lines = [f"# Potential issues in {meta.full_name}\n", "> AI-generated review: verify every finding manually.\n"]
    for path, items in bugs.items():
        lines.append(f"## `{path}`")
        for bug in items:
            lines.append(f"- **[{bug.severity.upper()}] {bug.title}** ({bug.line_hint})\n  - Why: {bug.explanation}\n  - Fix: {bug.suggested_fix}")
    if not bugs:
        lines.append("No significant issues were flagged in the analysed files. This is not proof that the repository is bug-free.")
    (out / "BUGS.md").write_text("\n".join(lines), encoding="utf-8")
    report = {"repo": meta.model_dump(), "selected_files": [f.path for f in files],
              "tree_truncated": truncated, "summaries": summaries,
              "bugs": {p: [b.model_dump() for b in values] for p, values in bugs.items()}}
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="GitHub Repository Intelligence Platform")
    parser.add_argument("repo", help="owner/name, e.g. psf/requests")
    parser.add_argument("--max-files", type=int, default=12, help="number of source files to analyse (1-50)")
    parser.add_argument("--out", default="report", help="output directory")
    args = parser.parse_args()
    try:
        run_analysis(args.repo, args.max_files, args.out)
    except GitHubError as exc:
        raise SystemExit(f"GitHub error: {exc}") from exc
    except Exception as exc:
        raise SystemExit(f"Analysis failed: {exc}. Check GROQ_API_KEY and GROQ_MODEL in .env.") from exc
    print(f"\nDone. Reports written to {args.out}/")


if __name__ == "__main__":
    main()
