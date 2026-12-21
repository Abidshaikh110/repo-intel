from repo_intel import config
from repo_intel.selection import Candidate, is_candidate, rank_candidates


def ranked(*items):
    return [c.path for c in rank_candidates([Candidate(p, s) for p, s in items])]


def test_source_beats_lockfiles_changelogs_and_docs():
    order = ranked(
        ("package-lock.json", 59000), ("CHANGELOG.md", 40000), ("README.md", 5000),
        ("docs/guide.md", 9000), ("src/core/engine.py", 8000), ("src/api/routes.py", 6000),
        ("setup.py", 900),
    )
    # lockfile is excluded by is_candidate; here it is ranked last among non-code
    assert order[:3] == ["src/core/engine.py", "src/api/routes.py", "setup.py"]
    assert order.index("README.md") < order.index("CHANGELOG.md")


def test_lockfiles_and_generated_files_are_not_candidates():
    for name in ("package-lock.json", "yarn.lock", "app.min.js", "x.js.map", "a_pb2.py"):
        assert not is_candidate(name, 100), name


def test_empty_and_oversized_files_are_not_candidates():
    assert not is_candidate("pkg/__init__.py", 0)
    assert not is_candidate("big.py", config.MAX_FILE_BYTES + 1)
    assert is_candidate("ok.py", 10)


def test_skip_folders_and_traversal_rejected():
    assert not is_candidate("node_modules/x/index.js", 100)
    assert not is_candidate(".repo_intel_cache/abc.json", 100)
    assert not is_candidate("../evil.py", 100)
    assert not is_candidate("/abs/evil.py", 100)


def test_entrypoints_and_tests_ordering():
    order = ranked(("tests/test_x.py", 3000), ("lib/util.py", 3000), ("main.py", 3000))
    assert order == ["main.py", "lib/util.py", "tests/test_x.py"]


def test_ranking_is_deterministic():
    items = [("b.py", 500), ("a.py", 500), ("c.py", 500)]
    assert ranked(*items) == ranked(*reversed(items)) == ["a.py", "b.py", "c.py"]


def test_peripheral_folders_rank_below_real_source():
    # Seen live on psf/requests: docs/conf.py used to outrank the library itself.
    order = ranked(
        ("docs/conf.py", 20000), ("examples/demo.py", 9000),
        ("src/requests/adapters.py", 20000), ("src/requests/api.py", 6000),
    )
    assert order[:2] == ["src/requests/adapters.py", "src/requests/api.py"]
