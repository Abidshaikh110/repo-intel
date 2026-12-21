"""Typed data models for GitHub metadata and AI analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RepoMeta(BaseModel):
    full_name: str
    description: str = ""
    language: str = "unknown"
    stars: int = 0
    default_branch: str = "main"
    html_url: str = ""
    forks: int = 0
    open_issues: int = 0
    license_name: str = "Not specified"
    private: bool = False
    ref: str = ""  # branch, tag or commit the user asked for ("" = default branch)
    commit_sha: str = ""  # resolved commit that was actually analysed

    @classmethod
    def from_api(cls, data: dict) -> RepoMeta:
        license_data = data.get("license") or {}

        return cls(
            full_name=data["full_name"],
            description=data.get("description") or "",
            language=data.get("language") or "unknown",
            stars=data.get("stargazers_count") or 0,
            default_branch=data.get("default_branch") or "main",
            html_url=data.get("html_url") or "",
            forks=data.get("forks_count") or 0,
            open_issues=data.get("open_issues_count") or 0,
            license_name=(
                license_data.get("spdx_id")
                or license_data.get("name")
                or "Not specified"
            ),
            private=bool(data.get("private", False)),
        )


class SourceFile(BaseModel):
    path: str
    size: int
    content: str
    sha: str = ""


class RepoSnapshot(BaseModel):
    """Everything fetched from a repository (GitHub or ZIP) for analysis."""

    tree: list[str] = Field(
        default_factory=list,
        description="All candidate source paths, most important first",
    )
    files: list[SourceFile] = Field(default_factory=list)
    indexed_files: list[SourceFile] = Field(
        default_factory=list,
        description="Extra files kept only for Ask AI search and the import graph",
    )
    truncated: bool = Field(
        default=False,
        description="True when the file listing itself was cut short "
        "(GitHub API truncation or the ZIP candidate cap)",
    )
    errors: dict[str, str] = Field(
        default_factory=dict,
        description="Files selected for analysis that could not be fetched",
    )


class BugFinding(BaseModel):
    severity: Literal["low", "medium", "high"]
    title: str = Field(description="Short name of the potential issue")
    line_hint: str = Field(
        description="Function name or approximate line(s); do not invent exact lines"
    )
    explanation: str = Field(description="Evidence-based explanation of the problem")
    suggested_fix: str
    evidence: str = Field(
        default="",
        description="Exact line(s) copied from the file that prove the issue",
    )
    confidence: Literal["low", "medium", "high"] = "medium"


class FileBugReport(BaseModel):
    findings: list[BugFinding] = Field(default_factory=list)


class FileAnalysis(BaseModel):
    summary: str = Field(
        description="Concise explanation of the file's purpose and important logic"
    )
    findings: list[BugFinding] = Field(default_factory=list)
    truncated: bool = Field(
        default=False,
        description="True when only the start of a long file was analysed",
    )
    dropped_findings: int = Field(
        default=0,
        description="Findings discarded because their evidence is not in the file",
    )
