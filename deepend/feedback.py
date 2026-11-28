"""/deepend:feedback: a short report about how deepend works on this computer, for a GitHub issue.

The report holds only: the deepend and Python versions, the system, the `deepend doctor` result, and for each
course the kind of source, its size, and where the learner stopped (module number and stage). It never holds
course text, course titles or names, lesson titles, notes, learner.md, keys, or paths under the home folder.
deepend writes it to a file on this computer and prints it. It goes to GitHub only after the learner says yes.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

from . import __version__
from .store import course_dir, load_state, read_json, state_dir, today

REPO = "rakshanNagesh19205/deepend"
SECRET = re.compile(r"(fc-[A-Za-z0-9]{8,}|sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|xox[a-z]-[A-Za-z0-9-]{8,}|"
                    r"AKIA[0-9A-Z]{12,}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
URL_LIMIT = 7000     # a prefilled GitHub issue address must stay short


def _course_names() -> list[str]:
    """Names that would say what the learner studies: course folder names, slugs, and titles."""
    try:
        from . import library
        items = library.courses()
    except Exception:  # noqa: BLE001
        return []
    names = set()
    for c in items:
        names.update({c.get("slug", ""), c.get("title", ""), Path(c.get("folder", "")).name})
    return sorted((n for n in names if len(n) >= 3), key=len, reverse=True)


def redact(text: str, names: list[str] | None = None) -> str:
    """No home folder, user name, course names, keys, or e-mail addresses."""
    home = str(Path.home())
    text = text.replace(home, "~")
    for n in (names if names is not None else _course_names()):
        text = text.replace(n, "<course>")
    user = os.environ.get("USER") or os.environ.get("USERNAME") or ""
    if len(user) >= 3:
        text = re.sub(rf"\b{re.escape(user)}\b", "<user>", text)
    return SECRET.sub("<removed>", text)


def _courses() -> list[dict]:
    """Size and stopping point of each course. No names or titles: 'course 1', 'course 2', ..."""
    try:
        from . import library
        items = library.courses()
    except Exception:  # noqa: BLE001  (a report must work even when the library is broken)
        return []
    out = []
    for i, c in enumerate(items[:8], 1):
        folder, slug = Path(c["folder"]), c["slug"]
        cd = course_dir(folder, slug)
        course = read_json(cd / "course.json", {}) or {}
        plan = read_json(cd / "modules.json", None) or {}
        recs = load_state(folder, slug).get("modules", {})
        mods = [m for m in plan.get("modules", []) if m.get("id") != "m00"]
        done = sum(1 for m in mods if recs.get(m["id"], {}).get("status") in ("done", "skipped"))
        cur = next((m for m in mods if recs.get(m["id"], {}).get("status") not in ("done", "skipped")), None)
        stage = recs.get(cur["id"], {}).get("stage") or "not started" if cur else "finished"
        lessons = sum(len(ch.get("lectures", [])) for ch in course.get("chapters", []))
        out.append({"n": i, "source": course.get("source", "?"), "lessons": lessons,
                    "modules": len(mods), "done": done, "stopped_at": (f"module {mods.index(cur) + 1}, {stage}"
                                                                     if cur else "finished"),
                    "last_used_days": int((time.time() - c["last"]) // 86400) if c.get("last") else None})
    return out


def _claude_version() -> str:
    exe = shutil.which("claude")
    if not exe:
        return "not found"
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10)
        return (r.stdout or r.stderr).strip().splitlines()[0][:60] if r.returncode == 0 else "unknown"
    except (OSError, subprocess.SubprocessError, IndexError):
        return "unknown"


def build(root: Path, note: str = "", doctor_checks: list[dict] | None = None) -> str:
    if doctor_checks is None:
        from .doctor import checks
        try:
            doctor_checks = checks(root)
        except Exception as e:  # noqa: BLE001
            doctor_checks = [{"level": "?", "name": "doctor", "detail": f"failed: {type(e).__name__}", "fix": ""}]
    lines = ["## What happened", "", (note.strip() or "<write in 1 to 3 sentences what you did and what went wrong>"),
             "", "## Setup", "",
             f"- deepend: {__version__}",
             f"- Python: {sys.version.split()[0]}",
             f"- System: {platform.system()} {platform.release()} ({platform.machine()})",
             f"- Claude Code: {_claude_version()}",
             f"- Plugin mode: {'yes' if os.environ.get('DEEPEND_PLUGIN') else 'no'}",
             "", "## deepend doctor", ""]
    for c in doctor_checks:
        lines.append(f"- {c['level']} {c['name']}: {c['detail']}")
    lines += ["", "## Courses (no names, titles, or text)", ""]
    cs = _courses()
    if not cs:
        lines.append("- none")
    for c in cs:
        ago = "" if c["last_used_days"] is None else f", last used {c['last_used_days']} days ago"
        lines.append(f"- course {c['n']}: source {c['source']}, {c['lessons']} lessons, "
                     f"{c['done']} of {c['modules']} modules done, stopped at {c['stopped_at']}{ago}")
    lines += ["", "_Made with `deepend feedback`. It holds no course text and nothing from learner.md._"]
    return redact("\n".join(lines))


def save(text: str) -> Path:
    d = state_dir() / "feedback"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"report-{today()}-{int(time.time()) % 100000}.md"
    p.write_text(text, encoding="utf-8")
    return p


def title_of(text: str) -> str:
    m = re.search(r"## What happened\n\n(.+)", text)
    first = (m.group(1).strip() if m else "").split(". ")[0]
    if not first or first.startswith("<"):
        first = "Feedback"
    return f"[feedback] {first[:70]}"


def send(path: Path, open_browser: bool = True) -> str:
    """Open a GitHub issue with the report. With the GitHub CLI signed in: create it. Otherwise: open the
    new-issue page with the report filled in, so the learner clicks Submit. Returns what happened."""
    text = path.read_text(encoding="utf-8")
    title = title_of(text)
    gh = shutil.which("gh")
    if gh:
        r = subprocess.run([gh, "issue", "create", "--repo", REPO, "--title", title, "--body-file", str(path)],
                           capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and "github.com" in r.stdout:
            return f"Created: {r.stdout.strip().splitlines()[-1]}"
    body = text if len(text) <= URL_LIMIT else text[:URL_LIMIT] + "\n\n(cut to fit; the full report is on my computer)"
    url = (f"https://github.com/{REPO}/issues/new?" +
           urllib.parse.urlencode({"title": title, "body": body}))
    if open_browser:
        webbrowser.open(url)
    return f"Opened the GitHub issue page with the report filled in. Click 'Submit new issue' to send it.\n{url[:120]}..."
