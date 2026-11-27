import pytest


@pytest.fixture(autouse=True)
def _no_desktop_notifications(monkeypatch):
    monkeypatch.setenv("DEEPEND_NOTIFY", "0")


@pytest.fixture(autouse=True)
def _isolated_state(monkeypatch, tmp_path):
    # never touch the real ~/.deepend, and never pick up a workspace from the folder the tests run in
    monkeypatch.setenv("DEEPEND_STATE", str(tmp_path / "deepend-state"))
    monkeypatch.setenv("DEEPEND_LIBRARY", str(tmp_path / "library"))
    monkeypatch.delenv("DEEPEND_HOME", raising=False)
    monkeypatch.delenv("DEEPEND_PLUGIN", raising=False)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def _no_progress_page(monkeypatch):
    monkeypatch.setenv("DEEPEND_NO_WATCH", "1")
    monkeypatch.setenv("DEEPEND_NO_BROWSER", "1")


@pytest.fixture(autouse=True)
def _no_network_pages(monkeypatch):
    # page readers never reach the network in tests; a test that needs pages passes its own fakes
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)
    monkeypatch.delenv("FIRECRAWL_API_URL", raising=False)
    from deepend import firecrawl
    from deepend.ingest import pages

    def no_post(url, body, headers, timeout=90):
        return 0, {"error": "no network in tests"}

    def no_get(url, timeout=30):
        raise OSError("no network in tests")

    monkeypatch.setattr(firecrawl, "_post", no_post)
    monkeypatch.setattr(pages, "_get", no_get)
