"""Small, defensive GitHub REST API client."""
import base64
from pathlib import PurePosixPath
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from . import config
from .models import RepoMeta, SourceFile


class GitHubError(RuntimeError):
    """A GitHub API or repository-access error suitable for displaying to users."""


class GitHubClient:
    def __init__(self, token: str | None = None, timeout: int = 25):
        self.session = requests.Session()
        retry_policy = Retry(
            total=3,
            connect=3,
            read=2,
            status=2,
            backoff_factor=0.7,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry_policy)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.timeout = timeout
        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "repo-intel-platform",
        })
        token = config.GITHUB_TOKEN if token is None else token
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

    def _get(self, path: str, **params) -> dict:
        try:
            resp = self.session.get(f"{config.GITHUB_API}{path}", params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise GitHubError("Could not connect to GitHub after automatic retries. Check your internet connection, VPN/proxy, or try again later.") from exc
        if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
            reset = resp.headers.get("X-RateLimit-Reset")
            hint = f" Rate limit resets at Unix time {reset}." if reset else ""
            raise GitHubError("GitHub API rate limit reached. Add a read-only GITHUB_TOKEN to your .env file." + hint)
        if resp.status_code == 404:
            raise GitHubError("Repository or file not found. Check the owner/repository name and repository access.")
        if resp.status_code == 401:
            raise GitHubError("GitHub rejected the token. Check GITHUB_TOKEN or remove an expired token.")
        if resp.status_code == 403:
            raise GitHubError("GitHub denied this request. Check token permissions or repository access.")
        try:
            resp.raise_for_status()
        except requests.HTTPError as exc:
            raise GitHubError(f"GitHub API returned HTTP {resp.status_code}: {resp.text[:300]}") from exc
        try:
            return resp.json()
        except ValueError as exc:
            raise GitHubError("GitHub returned an invalid JSON response.") from exc

    @staticmethod
    def validate_repo_name(full_name: str) -> str:
        name = full_name.strip().strip("/")
        parts = name.split("/")
        if len(parts) != 2 or not all(parts) or any(p in {".", ".."} for p in parts):
            raise GitHubError("Enter a repository as owner/name, for example: psf/requests")
        return "/".join(quote(p, safe="-") for p in parts)

    def get_repo(self, full_name: str) -> RepoMeta:
        safe_name = self.validate_repo_name(full_name)
        return RepoMeta.from_api(self._get(f"/repos/{safe_name}"))

    def list_code_paths(self, meta: RepoMeta) -> tuple[list[tuple[str, int]], bool]:
        branch = quote(meta.default_branch, safe="")
        tree = self._get(f"/repos/{meta.full_name}/git/trees/{branch}", recursive="1")
        out = []
        for node in tree.get("tree", []):
            if node.get("type") != "blob":
                continue
            path = node.get("path", "")
            p = PurePosixPath(path)
            if p.suffix.lower() not in config.CODE_EXTENSIONS:
                continue
            if set(p.parts[:-1]) & config.SKIP_PARTS or node.get("size", 0) > config.MAX_FILE_BYTES:
                continue
            out.append((path, node.get("size", 0)))
        out.sort(key=lambda x: (len(PurePosixPath(x[0]).parts), -x[1]))
        return out, bool(tree.get("truncated", False))

    def get_file(self, meta: RepoMeta, path: str) -> SourceFile:
        safe_path = quote(path, safe="/")
        safe_repo = self.validate_repo_name(meta.full_name)
        data = self._get(f"/repos/{safe_repo}/contents/{safe_path}", ref=meta.default_branch)
        if data.get("encoding") != "base64" or not data.get("content"):
            raise GitHubError(f"GitHub did not return a base64 file payload for {path}.")
        try:
            content = base64.b64decode(data["content"], validate=False).decode("utf-8", errors="replace")
        except (ValueError, KeyError) as exc:
            raise GitHubError(f"Could not decode {path}.") from exc
        return SourceFile(path=path, size=data.get("size", 0), content=content, sha=data.get("sha", ""))

    def fetch_sources(self, meta: RepoMeta, max_files: int) -> tuple[list[str], list[SourceFile], bool]:
        if not 1 <= max_files <= 50:
            raise GitHubError("Choose between 1 and 50 files to analyse.")
        paths, truncated = self.list_code_paths(meta)
        files = []
        for path, _ in paths[:max_files]:
            files.append(self.get_file(meta, path))
        return [p for p, _ in paths], files, truncated
