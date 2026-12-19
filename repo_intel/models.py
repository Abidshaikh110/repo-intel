
"""Typed data models for GitHub metadata and AI analysis."""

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

    @classmethod
    def from_api(cls, data: dict) -> "RepoMeta":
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
        )


class SourceFile(BaseModel):
    path: str
    size: int
    content: str
    sha: str = ""


class BugFinding(BaseModel):
    severity: Literal["low", "medium", "high"]
    title: str = Field(
        description="Short name of the potential issue"
    )
    line_hint: str = Field(
        description="Function name or approximate line(s); do not invent exact lines"
    )
    explanation: str = Field(
        description="Evidence-based explanation of the problem"
    )
    suggested_fix: str


class FileBugReport(BaseModel):
    findings: list[BugFinding] = Field(default_factory=list)


class FileAnalysis(BaseModel):
    summary: str = Field(
        description="Concise explanation of the file's purpose and important logic"
    )
    findings: list[BugFinding] = Field(default_factory=list)
