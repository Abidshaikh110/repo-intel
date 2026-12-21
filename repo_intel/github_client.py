"""Small, defensive GitHub REST API client."""

from __future__ import annotations

import base64
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from . import config
from .models import RepoMeta, RepoSnapshot, SourceFile
from .selection import Candidate, is_candidate, rank_candidates

log = logging.getLogger(__name__)

MAX_FILES_LIMIT = 50
UNAUTHENTICATED_INDEX_CAP = 10
FETCH_WORKERS = 6
_NAME_PART = re.compile(r"^[A-Za-z0-9_.-]+$")
_REF = re.compile(r"^[A-Za-z0-9._/@+-]{1,200}$")


class GitHubError(RuntimeError):
    """A GitHub API or repository-access error suitable for displaying to users."""


class GitHubRateLimitError(GitHubError):
    """The GitHub API rate limit (primary or secondary) was hit."""


def parse_repo_reference(value: str) -> str:
    """Turn ``owner/repo`` or a GitHub URL into ``owner/repo``.

    Accepts ``https://github.com/o/r``, ``github.com/o/r/tree/main``,
    ``git@github.com:o/r.git`` and ``o/r.git``.
    """
    value = (value or "").strip()
    if not value:
        raise GitHubError("Enter a GitHub repository.")

    lowered = value.lower()
    if lowered.startswith("git@github.com:"):
        value = value.split(":", 1)[1]
    elif lowered.startswith(("http://", "https://")) or lowered.startswith(
        ("github.com/", "www.github.com/")
    ):
        parsed = urlparse(value if "://" in value else "https://" + value)
        if (parsed.hostname or "").lower() not in {"github.com", "www.github.com"}:
            raise GitHubError("Please enter a valid github.com repository URL.")
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) < 2:
            raise GitHubError("The URL must contain an owner and repository name.")
        value = f"{parts[0]}/{parts[1]}"

    value = value.strip().strip("/")
    if value.lower().endswith(".git"):
        value = value[:-4]

    if len(value.split("/")) != 2:
        raise GitHubError("Use owner/repository or a GitHub repository URL.")
    return value


class GitHubClient:
    def __init__(self, token: str | None = None, timeout: int = 25):
        self.session = requests.Session()
        retry_policy = Retry(
            total=3,
            connect=3,
            read=2,
            status=2,
            backoff_factor=0.7,
            status_forcelist=(500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry_policy, pool_maxsize=FETCH_WORKERS * 2)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.timeout = timeout
        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "repo-intel",
        })
        token = config.GITHUB_TOKEN if token is None else token
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

    # ------------------------------------------------------------------ HTTP
    def _get(self, path: str, **params) -> dict:
        try:
            resp = self.session.get(
                f"{config.GITHUB_API}{path}", params=params, timeout=self.timeout
            )
        except requests.RequestException as exc:
            raise GitHubError(
                "Could not connect to GitHub after automatic retries. Check your "
                "internet connection, VPN/proxy, or try again later."
            ) from exc

        status = resp.status_code
        body = (resp.text or "")[:500].lower()
        if status == 429 or (
            status == 403
            and (
                resp.headers.get("X-RateLimit-Remaining") == "0"
                or "secondary rate limit" in body
                or resp.headers.get("Retry-After")
            )
        ):
            reset = resp.headers.get("X-RateLimit-Reset")
            hint = f" Rate limit resets at Unix time {reset}." if reset else ""
            raise GitHubRateLimitError(
                "GitHub API rate limit reached. Add a read-only GITHUB_TOKEN "
                "to your .env file or try again later." + hint
            )
        if status == 404:
            raise GitHubError(
                "Repository or file not found. Check the owner/repository name "
                "and repository access."
            )
        if status == 401:
            raise GitHubError(
                "GitHub rejected the token. Check GITHUB_TOKEN or remove an expired token."
            )
        if status == 403:
            raise GitHubError(
                "GitHub denied this request. Check token permissions or repository access."
            )
        try:
            resp.raise_for_status()
        except requests.HTTPError as exc:
            raise GitHubError(
                f"GitHub API returned HTTP {status}: {resp.text[:300]}"
            ) from exc
        try:
            return resp.json()
        except ValueError as exc:
            raise GitHubError("GitHub returned an invalid JSON response.") from exc

    # ------------------------------------------------------------ repository
    @staticmethod
    def validate_repo_name(full_name: str) -> str:
        name = (full_name or "").strip().strip("/")
        parts = name.split("/")
        if (
            len(parts) != 2
            or not all(parts)
            or any(p in {".", ".."} for p in parts)
            or not all(_NAME_PART.match(p) for p in parts)
        ):
            raise GitHubError("Enter a repository as owner/name, for example: psf/requests")
        return "/".join(quote(p, safe="-") for p in parts)

    @staticmethod
    def validate_ref(ref: str | None) -> str:
        """Check a user-supplied branch, tag or commit name."""
        ref = (ref or "").strip()
        if not ref:
            return ""
        if (
            not _REF.match(ref)
            or ".." in ref
            or ref.startswith(("/", "-"))
            or ref.endswith(("/", ".lock"))
            or "//" in ref
        ):
            raise GitHubError(
                "Branch, tag or commit contains unsupported characters."
            )
        return ref

    def get_repo(self, full_name: str, ref: str | None = None) -> RepoMeta:
        """Fetch metadata; accepts ``owner/name`` or any GitHub URL form.

        *ref* optionally selects a branch, tag or commit to analyse.
        """
        safe_name = self.validate_repo_name(parse_repo_reference(full_name))
        meta = RepoMeta.from_api(self._get(f"/repos/{safe_name}"))
        meta.ref = self.validate_ref(ref)
        return meta

    def _resolve_tree(self, meta: RepoMeta) -> str:
        """Resolve the chosen ref (or default branch) to an immutable tree SHA."""
        safe_repo = self.validate_repo_name(meta.full_name)
        ref = meta.ref or meta.default_branch
        data = self._get(f"/repos/{safe_repo}/commits/{quote(ref, safe='/')}")
        try:
            meta.commit_sha = data.get("sha", "") or ""
            return data["commit"]["tree"]["sha"]
        except (KeyError, TypeError) as exc:
            raise GitHubError(f"Could not resolve '{ref}' to a commit.") from exc

    def list_code_paths(
        self, meta: RepoMeta, pinned: list[str] | None = None
    ) -> tuple[list[Candidate], bool]:
        """Return ranked analysable files and whether GitHub truncated the tree."""
        safe_repo = self.validate_repo_name(meta.full_name)
        tree_sha = self._resolve_tree(meta)
        tree = self._get(f"/repos/{safe_repo}/git/trees/{tree_sha}", recursive="1")
        found = []
        for node in tree.get("tree", []):
            if node.get("type") != "blob":
                continue
            path = node.get("path", "")
            size = node.get("size", 0) or 0
            if is_candidate(path, size):
                found.append(Candidate(path=path, size=size, sha=node.get("sha", "")))
        return rank_candidates(found, pinned), bool(tree.get("truncated", False))

    def get_file(self, meta: RepoMeta, path: str, sha: str = "") -> SourceFile:
        """Fetch one file.

        When *sha* is known the immutable blob endpoint is used, so the content
        always matches the tree that was listed even if the branch has moved.
        """
        safe_repo = self.validate_repo_name(meta.full_name)
        if sha:
            data = self._get(f"/repos/{safe_repo}/git/blobs/{quote(sha, safe='')}")
        else:
            data = self._get(
                f"/repos/{safe_repo}/contents/{quote(path, safe='/')}",
                ref=meta.commit_sha or meta.ref or meta.default_branch,
            )

        encoding = data.get("encoding")
        content_b64 = data.get("content")
        # Empty files legitimately come back as an empty base64 payload.
        if encoding != "base64" or content_b64 is None:
            raise GitHubError(f"GitHub did not return a base64 file payload for {path}.")
        try:
            raw = base64.b64decode(content_b64, validate=False)
        except ValueError as exc:
            raise GitHubError(f"Could not decode {path}.") from exc
        if b"\x00" in raw[:8192]:
            raise GitHubError(f"{path} looks like a binary file and was skipped.")
        return SourceFile(
            path=path,
            size=data.get("size", len(raw)),
            content=raw.decode("utf-8", errors="replace"),
            sha=data.get("sha", sha) or sha,
        )

    def fetch_sources(
        self,
        meta: RepoMeta,
        max_files: int,
        pinned: list[str] | None = None,
        extra_files: int | None = None,
    ) -> RepoSnapshot:
        """List and download the most relevant files.

        The top *max_files* are returned in ``files`` (for AI analysis); the
        next *extra_files* are returned in ``indexed_files`` (search only). A
        file that cannot be fetched is recorded in ``snapshot.errors`` and does
        not abort the run. Rate-limit errors do abort, because every later
        request would fail too.
        """
        if not 1 <= max_files <= MAX_FILES_LIMIT:
            raise GitHubError(f"Choose between 1 and {MAX_FILES_LIMIT} files to analyse.")

        if extra_files is None:
            extra_files = config.INDEX_EXTRA_FILES
        if "Authorization" not in self.session.headers:
            extra_files = min(extra_files, UNAUTHENTICATED_INDEX_CAP)
        extra_files = max(0, extra_files)

        ranked, truncated = self.list_code_paths(meta, pinned)
        selected = ranked[:max_files]
        extras = ranked[max_files : max_files + extra_files]

        def fetch(candidate: Candidate):
            try:
                return candidate, self.get_file(meta, candidate.path, candidate.sha), None
            except GitHubRateLimitError:
                raise
            except GitHubError as exc:
                return candidate, None, str(exc)

        with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
            outcomes = list(pool.map(fetch, selected + extras))

        files, indexed, errors = [], [], {}
        for position, (candidate, source, error) in enumerate(outcomes):
            if position < len(selected):
                if source is not None:
                    files.append(source)
                else:
                    errors[candidate.path] = error or "Unknown error"
            elif source is not None:
                indexed.append(source)
            else:
                log.info("Index-only file %s skipped: %s", candidate.path, error)

        known = {c.path.lower() for c in ranked}
        for pin in pinned or []:
            if pin.lower() not in known:
                errors[pin] = "Pinned file not found among analysable files."

        return RepoSnapshot(
            tree=[c.path for c in ranked],
            files=files,
            indexed_files=indexed,
            truncated=truncated,
            errors=errors,
        )


__all__ = [
    "GitHubClient",
    "GitHubError",
    "GitHubRateLimitError",
    "parse_repo_reference",
]
