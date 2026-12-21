from repo_intel.models import FileAnalysis, RepoMeta


def test_repo_meta_handles_null_default_branch_and_license():
    meta = RepoMeta.from_api({"full_name": "demo/project", "default_branch": None, "license": None})
    assert meta.default_branch == "main"
    assert meta.license_name == "Not specified"
    assert meta.language == "unknown"
    assert meta.private is False


def test_repo_meta_reads_private_flag():
    assert RepoMeta.from_api({"full_name": "a/b", "private": True}).private is True


def test_file_analysis_defaults():
    result = FileAnalysis(summary="A small module")
    assert result.findings == []
    assert result.truncated is False
