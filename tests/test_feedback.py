"""/deepend:feedback: the report holds no course text, names, keys, or home paths, and sends nothing by itself."""
import json
import os
from pathlib import Path

from deepend import cli, feedback


def _course(lib: Path):
    """A course folder with a recognizable title, lesson text, and learner.md that must not leak."""
    ws = lib / "secret-course"
    cli.main(["--home", str(ws), "init"])
    cd = ws / ".deepend"
    cd.mkdir(parents=True, exist_ok=True)
    (cd / "course.json").write_text(json.dumps({
        "slug": "secret-course", "title": "Top Secret Course Title", "source": "pages",
        "chapters": [{"title": "Chapter X", "lectures": [{"id": "L001", "title": "Hidden lesson",
                                                       "segments": [{"start": 0, "end": 0, "text": "PRIVATE TEXT"}]}]}]}))
    (cd / "projects.json").write_text(json.dumps({"projects": [{"id": "p01", "title": "Hidden project"}]}))
    (cd / "modules.json").write_text(json.dumps({"modules": [{"id": "m01", "title": "Hidden module", "minutes": 20},
                                                             {"id": "m02", "title": "Other", "minutes": 20}]}))
    (cd / "state.json").write_text(json.dumps({"projects": {}, "modules": {"m01": {"status": "done"},
                                                                          "m02": {"status": "in_progress", "stage": "build"}}}))
    (ws / "learner.md").write_text("I work at Acme Corp on payroll. LEARNER-SECRET")
    return ws


def test_report_has_progress_but_no_names_text_or_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPEND_LIBRARY", str(tmp_path / "lib"))
    ws = _course(tmp_path / "lib")
    checks = [{"level": "OK", "name": "Workspace", "detail": f"{Path.home()}/deepend/secret-course key fc-abcdefghijkl"},
              {"level": "WARN", "name": "Mail", "detail": "me@example.com"}]
    text = feedback.build(ws, note="The import stopped.", doctor_checks=checks)
    assert "course 1: source pages, 1 lessons, 1 of 2 modules done, stopped at module 2, build" in text
    for leak in ("Top Secret", "Hidden", "PRIVATE TEXT", "LEARNER-SECRET", "Acme", "secret-course",
                 "fc-abcdefghijkl", "me@example.com", str(Path.home())):
        assert leak not in text, leak
    assert "## What happened\n\nThe import stopped." in text and "deepend:" in text


def test_feedback_command_saves_and_sends_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DEEPEND_LIBRARY", str(tmp_path / "lib"))
    called = []
    monkeypatch.setattr(feedback, "_claude_version", lambda: "test")
    monkeypatch.setattr(feedback, "send", lambda *a, **k: called.append("send"))
    monkeypatch.setattr(feedback.webbrowser, "open", lambda u: called.append(u))
    cli.main(["feedback", "--note", "Lesson page did not open."])
    out = capsys.readouterr().out
    assert "Nothing was sent" in out and not called
    saved = sorted((Path(os.environ["DEEPEND_STATE"]) / "feedback").glob("report-*.md"))
    assert saved and "Lesson page did not open." in saved[-1].read_text()


def test_send_without_gh_opens_a_filled_issue_page(tmp_path, monkeypatch):
    p = tmp_path / "r.md"
    p.write_text("## What happened\n\nThe check button failed. More words here.\n\n## Setup\n\n- deepend: 1")
    opened = []
    monkeypatch.setattr(feedback.shutil, "which", lambda name: None)
    monkeypatch.setattr(feedback.webbrowser, "open", lambda u: opened.append(u))
    msg = feedback.send(p)
    assert opened and opened[0].startswith(f"https://github.com/{feedback.REPO}/issues/new?")
    assert "title=%5Bfeedback%5D+The+check+button+failed" in opened[0] and "Submit new issue" in msg


def test_send_with_gh_creates_the_issue(tmp_path, monkeypatch):
    p = tmp_path / "r.md"
    p.write_text("## What happened\n\nIt broke.\n")
    calls = []

    class R:
        returncode, stdout, stderr = 0, "https://github.com/x/y/issues/7\n", ""
    monkeypatch.setattr(feedback.shutil, "which", lambda name: "/usr/bin/gh")
    monkeypatch.setattr(feedback.subprocess, "run", lambda cmd, **k: calls.append(cmd) or R())
    assert feedback.send(p) == "Created: https://github.com/x/y/issues/7"
    assert calls[0][:5] == ["/usr/bin/gh", "issue", "create", "--repo", feedback.REPO]
