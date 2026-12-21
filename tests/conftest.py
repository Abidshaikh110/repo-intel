import pytest

from repo_intel import analyzer, config, llm


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    """Never touch the real cache, the network, or real sleeps."""
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(config, "CACHE_TTL_SECONDS", 3600)
    monkeypatch.setattr(analyzer, "_pruned", False)
    monkeypatch.setattr(llm, "_sleep", lambda seconds: None)
    yield


class FakeResponse:
    def __init__(self, status=200, payload=None, headers=None, text=""):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}
        self.text = text

    def json(self):
        return self._payload

    def raise_for_status(self):
        import requests

        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")
