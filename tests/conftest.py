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
