from repo_intel.models import RepoMeta, FileAnalysis


def test_repo_meta_handles_null_default_branch_and_license():
    meta = RepoMeta.from_api({"full_name": "demo/project", "default_branch": None, "license": None})
    assert meta.default_branch == "main"
    assert meta.license_name == "Not specified"
    assert meta.language == "unknown"


def test_file_analysis_defaults_to_no_findings():
    result = FileAnalysis(summary="A small module")
    assert result.findings == []
