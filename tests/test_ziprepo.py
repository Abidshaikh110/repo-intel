import io
import stat
import zipfile

import pytest

from repo_intel import config, ziprepo
from repo_intel.ziprepo import ZipRepositoryError, read_zip_repository


def make_zip(entries: dict[str, str | bytes], symlinks=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
        for name in symlinks:
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, "target.py")
    return buf.getvalue()


def read(entries, max_files=8, name="proj.zip", **kw):
    return read_zip_repository(make_zip(entries, **kw), name, max_files)


def test_node_modules_do_not_count_against_entry_limit():
    # Regression: 6,000 skipped node_modules entries used to reject the ZIP.
    entries = {"proj/app.py": "print(1)\n" * 20}
    entries.update({f"proj/node_modules/p{i}/index.js": "x=1\n" for i in range(6000)})
    meta, snap = read(entries)
    assert [f.path for f in snap.files] == ["app.py"]


def test_source_ranked_above_docs_and_cache_files_ignored():
    # Regression: the old reader took the first N entries in archive order.
    meta, snap = read(
        {
            "proj/.repo_intel_cache/abc.json": "{}" * 50,
            "proj/docs/a.md": "# a\n" * 40,
            "proj/docs/b.md": "# b\n" * 40,
            "proj/tests/test_x.py": "def test():\n    pass\n" * 5,
            "proj/src/core.py": "def f():\n    return 1\n" * 10,
            "proj/src/main.py": "print('hi')\n" * 10,
        },
        max_files=3,
    )
    paths = [f.path for f in snap.files]
    assert paths[0] == "src/main.py" and "src/core.py" in paths
    assert not any("repo_intel_cache" in p for p in paths + snap.tree)
    assert meta.language == "Python"  # not "MD"


def test_common_root_folder_is_stripped_only_when_shared():
    _, snap = read({"proj/a.py": "x=1\n" * 30, "proj/b/c.py": "y=2\n" * 30})
    assert set(snap.tree) == {"a.py", "b/c.py"}
    _, snap = read({"one/a.py": "x=1\n" * 30, "two/b.py": "y=2\n" * 30})
    assert set(snap.tree) == {"one/a.py", "two/b.py"}


def test_symlinks_and_traversal_skipped():
    _, snap = read(
        {"proj/ok.py": "x=1\n" * 30, "../evil.py": "x=1\n" * 30, "/abs.py": "x=1\n" * 30},
        symlinks=["proj/link.py"],
    )
    assert snap.tree == ["ok.py"]


def test_binary_and_zero_byte_files_skipped():
    _, snap = read({"p/ok.py": "x=1\n" * 30, "p/blob.py": b"ab\x00" * 50, "p/empty.py": ""})
    assert [f.path for f in snap.files] == ["ok.py"]
    assert "blob.py" in snap.errors


def test_compression_bomb_ratio_skipped(monkeypatch):
    monkeypatch.setattr(ziprepo, "MAX_COMPRESSION_RATIO", 50)
    _, snap = read({"p/ok.py": "x=1\n" * 30, "p/bomb.py": "A" * 50000})
    assert "bomb.py" in snap.errors and "compression" in snap.errors["bomb.py"]
    assert [f.path for f in snap.files] == ["ok.py"]


def test_bad_inputs_have_friendly_errors(monkeypatch):
    with pytest.raises(ZipRepositoryError, match="not a valid ZIP"):
        read_zip_repository(b"nope", "x.zip", 5)
    with pytest.raises(ZipRepositoryError, match="No supported source files"):
        read({"p/readme.txt": "hi", "p/a.png": b"123"})
    monkeypatch.setattr(config, "MAX_ZIP_MB", 0)
    with pytest.raises(ZipRepositoryError, match="too large"):
        read({"p/a.py": "x=1\n" * 30})


def test_max_files_validated():
    with pytest.raises(ZipRepositoryError):
        read({"p/a.py": "x=1\n" * 30}, max_files=0)


def test_candidate_cap_marks_snapshot_truncated(monkeypatch):
    monkeypatch.setattr(config, "MAX_ZIP_CANDIDATES", 3)
    _, snap = read({f"p/f{i}.py": "x=1\n" * 30 for i in range(10)})

    assert snap.truncated
    assert len(snap.tree) == 10
    assert len(snap.candidate_paths) == 3
    assert set(snap.candidate_paths).issubset(set(snap.tree))


def test_metadata_and_hashes():
    meta, snap = read({"p/a.py": "x=1\n" * 30}, name="My Repo!!.zip")
    assert meta.full_name == "Local ZIP / My-Repo"
    assert len(snap.files[0].sha) == 64
