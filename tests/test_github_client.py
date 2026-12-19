import pytest
from repo_intel.github_client import GitHubClient, GitHubError


def test_validate_repo_name_accepts_owner_repo():
    assert GitHubClient.validate_repo_name("psf/requests") == "psf/requests"


@pytest.mark.parametrize("value", ["", "owner", "owner/repo/extra", "../repo", "owner/.."])
def test_validate_repo_name_rejects_invalid_input(value):
    with pytest.raises(GitHubError):
        GitHubClient.validate_repo_name(value)
