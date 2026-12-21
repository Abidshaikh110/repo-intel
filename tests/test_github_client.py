import base64
from unittest.mock import patch

import pytest
from conftest import FakeResponse

from repo_intel.github_client import (
    GitHubClient,
    GitHubError,
    GitHubRateLimitError,
    parse_repo_reference,
)
from repo_intel.models import RepoMeta

META = RepoMeta(full_name="o/r")


def b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


# ---------------------------------------------------------------- names/URLs
def test_validate_repo_name_accepts_owner_repo():
    assert GitHubClient.validate_repo_name("psf/requests") == "psf/requests"


@pytest.mark.parametrize(
    "value", ["", "owner", "owner/repo/extra", "../repo", "owner/..", "o w/repo", "a/b c"]
)
def test_validate_repo_name_rejects_invalid_input(value):
    with pytest.raises(GitHubError):
        GitHubClient.validate_repo_name(value)


@pytest.mark.parametrize(
    "value",
    [
        "psf/requests",
        "https://github.com/psf/requests",
        "https://www.github.com/psf/requests/",
        "github.com/psf/requests/tree/main/src",
        "http://github.com/psf/requests.git",
        "git@github.com:psf/requests.git",
        "psf/requests.git",
        "  psf/requests  ",
    ],
)
def test_parse_repo_reference_accepts_common_forms(value):
    assert parse_repo_reference(value) == "psf/requests"


@pytest.mark.parametrize(
    "value", ["", "psf", "https://gitlab.com/psf/requests", "https://github.com/psf"]
)
def test_parse_repo_reference_rejects_bad_input(value):
    with pytest.raises(GitHubError):
        parse_repo_reference(value)


def test_repo_name_containing_github_dot_com_is_not_treated_as_url():
    # Regression: the old substring check mistook this for a URL.
    assert parse_repo_reference("owner/github.com-tools") == "owner/github.com-tools"


# ---------------------------------------------------------------- HTTP errors
def client_with(response):
    client = GitHubClient(token="t")
    client.session.get = lambda *a, **k: response
    return client


def test_primary_rate_limit_detected():
    resp = FakeResponse(403, headers={"X-RateLimit-Remaining": "0"})
    with pytest.raises(GitHubRateLimitError):
        client_with(resp)._get("/x")


def test_secondary_rate_limit_and_429_detected():
    with pytest.raises(GitHubRateLimitError):
        client_with(FakeResponse(403, text="You have exceeded a secondary rate limit"))._get("/x")
    with pytest.raises(GitHubRateLimitError):
        client_with(FakeResponse(429))._get("/x")


def test_plain_403_and_404_are_distinct():
    with pytest.raises(GitHubError) as e403:
        client_with(FakeResponse(403))._get("/x")
    assert not isinstance(e403.value, GitHubRateLimitError)
    with pytest.raises(GitHubError, match="not found"):
        client_with(FakeResponse(404))._get("/x")


# ---------------------------------------------------------------- files
def test_empty_file_is_returned_not_an_error():
    # Regression: an empty __init__.py used to abort the whole analysis.
    gh = GitHubClient(token="t")
    with patch.object(gh, "_get", return_value={"encoding": "base64", "content": "", "size": 0, "sha": "e69"}):
        f = gh.get_file(META, "pkg/__init__.py", sha="e69")
    assert f.content == "" and f.path == "pkg/__init__.py"


def test_blob_endpoint_used_when_sha_known():
    gh = GitHubClient(token="t")
    calls = []

    def fake_get(path, **params):
        calls.append(path)
        return {"encoding": "base64", "content": b64("x=1\n"), "size": 4, "sha": "abc"}

    with patch.object(gh, "_get", side_effect=fake_get):
        gh.get_file(META, "a.py", sha="abc")
        gh.get_file(META, "a.py")
    assert calls[0].endswith("/git/blobs/abc")
    assert "/contents/a.py" in calls[1]


def test_binary_content_rejected():
    gh = GitHubClient(token="t")
    payload = {"encoding": "base64", "content": base64.b64encode(b"ab\x00cd").decode(), "size": 5}
    with patch.object(gh, "_get", return_value=payload), pytest.raises(GitHubError, match="binary"):
        gh.get_file(META, "x.py")


def test_missing_payload_is_an_error():
    gh = GitHubClient(token="t")
    with patch.object(gh, "_get", return_value={"encoding": "none"}), pytest.raises(GitHubError):
        gh.get_file(META, "x.py")


# ---------------------------------------------------------------- listing
TREE = {
    "truncated": False,
    "tree": [
        {"type": "blob", "path": p, "size": s, "sha": f"sha-{p}"}
        for p, s in [
            ("package-lock.json", 59000), ("CHANGELOG.md", 40000), ("README.md", 5000),
            ("src/engine.py", 8000), ("src/api.py", 6000), ("pkg/__init__.py", 0),
            ("node_modules/x/i.js", 100), ("logo.png", 500),
        ]
    ] + [{"type": "tree", "path": "src"}],
}


def routed(tree=TREE, blob=None, fail=()):
    """Fake GitHub: ref -> commit -> tree -> blobs."""
    calls = []

    def fake_get(path, **params):
        calls.append(path)
        if "/commits/" in path:
            return {"sha": "c0ffee", "commit": {"tree": {"sha": "t1"}}}
        if path.endswith("/git/trees/t1"):
            return tree
        for marker in fail:
            if marker in path:
                raise GitHubError("boom")
        if blob is not None:
            return blob(path)
        return {"encoding": "base64", "content": b64("print(1)\n" * 5), "size": 45, "sha": "s"}

    fake_get.calls = calls
    return fake_get


def test_list_code_paths_ranks_and_filters():
    gh = GitHubClient(token="t")
    with patch.object(gh, "_get", side_effect=routed()):
        cands, truncated = gh.list_code_paths(META)
    paths = [c.path for c in cands]
    assert paths[:2] == ["src/engine.py", "src/api.py"]
    assert not {"package-lock.json", "pkg/__init__.py", "node_modules/x/i.js", "logo.png"} & set(paths)
    assert cands[0].sha == "sha-src/engine.py" and truncated is False


def test_fetch_sources_isolates_single_file_failures():
    gh = GitHubClient(token="t")
    with patch.object(gh, "_get", side_effect=routed(fail=("sha-src%2Fapi.py",))):
        snap = gh.fetch_sources(META, 3, extra_files=0)
    # ranked: engine.py, api.py, README.md -> api.py fails, the rest survive
    assert [f.path for f in snap.files] == ["src/engine.py", "README.md"]
    assert list(snap.errors) == ["src/api.py"] and "boom" in snap.errors["src/api.py"]
    assert snap.tree[0] == "src/engine.py"


def test_fetch_sources_aborts_on_rate_limit():
    gh = GitHubClient(token="t")

    def blob(path):
        raise GitHubRateLimitError("limit")

    with patch.object(gh, "_get", side_effect=routed(blob=blob)), pytest.raises(GitHubRateLimitError):
        gh.fetch_sources(META, 3)


@pytest.mark.parametrize("n", [0, 51, -1])
def test_fetch_sources_validates_max_files(n):
    with pytest.raises(GitHubError):
        GitHubClient(token="t").fetch_sources(META, n)


# ------------------------------------------------- refs, pins, index files
@pytest.mark.parametrize("ref", ["main", "v1.2.3", "feature/new-ui", "a1b2c3d4e5f6", ""])
def test_valid_refs(ref):
    assert GitHubClient.validate_ref(ref) == ref


@pytest.mark.parametrize("ref", ["../etc", "a b", "-rf", "x;rm", "feat//x", "/lead", "trail/", "x.lock"])
def test_invalid_refs_rejected(ref):
    with pytest.raises(GitHubError):
        GitHubClient.validate_ref(ref)


def test_ref_is_resolved_to_a_commit_and_tree():
    gh = GitHubClient(token="t")
    meta = RepoMeta(full_name="o/r", ref="feature/x")
    route = routed()
    with patch.object(gh, "_get", side_effect=route):
        gh.list_code_paths(meta)
    assert any(c.endswith("/commits/feature/x") for c in route.calls)
    assert meta.commit_sha == "c0ffee"


def test_default_branch_used_when_no_ref():
    gh = GitHubClient(token="t")
    route = routed()
    with patch.object(gh, "_get", side_effect=route):
        gh.list_code_paths(META)
    assert any(c.endswith("/commits/main") for c in route.calls)


def test_pinned_files_are_analysed_first_and_missing_pins_reported():
    gh = GitHubClient(token="t")
    with patch.object(gh, "_get", side_effect=routed()):
        snap = gh.fetch_sources(META, 2, pinned=["CHANGELOG.md", "nope.py"], extra_files=0)
    assert [f.path for f in snap.files][0] == "CHANGELOG.md"
    assert "nope.py" in snap.errors and "not found" in snap.errors["nope.py"]


def test_extra_files_are_fetched_for_search_but_not_analysed():
    gh = GitHubClient(token="t")
    with patch.object(gh, "_get", side_effect=routed()):
        snap = gh.fetch_sources(META, 2, extra_files=5)
    assert [f.path for f in snap.files] == ["src/engine.py", "src/api.py"]
    assert [f.path for f in snap.indexed_files] == ["README.md", "CHANGELOG.md"]


def test_failed_index_only_file_is_silent_but_analysed_file_failure_is_reported():
    gh = GitHubClient(token="t")
    with patch.object(gh, "_get", side_effect=routed(fail=("sha-README.md",))):
        snap = gh.fetch_sources(META, 2, extra_files=5)
    assert [f.path for f in snap.indexed_files] == ["CHANGELOG.md"]
    assert snap.errors == {}


def test_index_depth_is_capped_without_a_token():
    gh = GitHubClient(token="")
    big = {"truncated": False, "tree": [
        {"type": "blob", "path": f"src/m{i}.py", "size": 500, "sha": f"s{i}"} for i in range(40)]}
    with patch.object(gh, "_get", side_effect=routed(tree=big)):
        snap = gh.fetch_sources(META, 2, extra_files=30)
    assert len(snap.indexed_files) == 10  # protects the 60 requests/hour anonymous quota
