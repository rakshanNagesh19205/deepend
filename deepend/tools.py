"""Zero-token scripts for repetitive tasks: check, chaos, kb, publish, notion render.

Rule for the tutor (see CLAUDE.md): use these scripts instead of doing the task by hand.
If a script fails or misses a case, fix the script, add a test, and log it in CHANGELOG.md.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from .store import (course_dir, list_courses, load_state, read_json, save_state, slugify,
                    write_json, write_text)
from .store import log_event as _log

ICON = {"done": "✅", "in_progress": "🔨", "built": "🔨", "quizzed": "🔨", "chaos_passed": "🔨",
        "not_started": "⏳", "skipped": "⏭️"}
SKIP_COPY = shutil.ignore_patterns(".git", "node_modules", ".venv", "venv", "__pycache__", ".DS_Store")


# ---------------------------------------------------------------- shared progress logic

def projects(root: Path, slug: str) -> list[dict]:
    return read_json(course_dir(root, slug) / "projects.json", {"projects": []})["projects"]


def status_of(state: dict, pid: str) -> str:
    return state["projects"].get(pid, {}).get("status", "not_started")


def next_project(root: Path, slug: str, known: set[str] | None = None) -> dict | None:
    from .pipeline import known_concepts
    known = set(known_concepts(root)) if known is None else known
    st = load_state(root, slug)
    done = {pid for pid, v in st["projects"].items() if v.get("status") in ("done", "skipped")}
    for p in projects(root, slug):
        s = status_of(st, p["id"])
        if s in ("done", "skipped"):
            continue
        if all(x in done for x in p.get("prereqs", [])):
            all_known = bool(p.get("concepts")) and all(c.lower() in known for c in p["concepts"])
            return {**p, "status": s, "can_test_out": all_known}
    return None


def build_dir(root: Path, slug: str, pid: str) -> Path:
    from .store import is_single
    return root / "projects" / pid if is_single(root) else root / "build" / slug / pid


def bar(done: int, total: int, width: int = 10) -> str:
    filled = round(width * done / total) if total else 0
    return "▓" * filled + "░" * (width - filled)


# ---------------------------------------------------------------- check

def check(root: Path, slug: str, pid: str, timeout: int = 120, approve: list[str] | None = None) -> dict:
    """Run every 'run' check that has a command. Print only what matters: failures and open checks.
    A command that checkcmd.review() does not call safe runs only after the learner said yes to that exact text
    (`approve` holds the check IDs that the learner approved in this call)."""
    from . import checkcmd
    pdir = course_dir(root, slug) / "projects" / pid
    checks = read_json(pdir / "checks.json", [])
    bdir = build_dir(root, slug, pid)
    if not bdir.exists():
        raise SystemExit(f"No build folder: {bdir}. Run /learn first.")
    results = []
    for c in checks:
        cmd = c.get("command")
        if c.get("how") != "run" or not cmd:
            results.append({"id": c.get("id"), "what": c.get("what"), "result": "TUTOR", "how": c.get("how")})
            continue
        why = checkcmd.review(cmd)
        if why and c.get("id") in (approve or []):
            checkcmd.approve(pdir, cmd)
        if why and not checkcmd.approved(pdir, cmd):
            results.append({"id": c.get("id"), "what": c.get("what"), "result": "ASK", "command": cmd, "why": why})
            continue
        try:
            r = subprocess.run(cmd, shell=True, cwd=bdir, capture_output=True, text=True, timeout=timeout)
            out = (r.stdout + r.stderr)
            ok = r.returncode == 0 and (not c.get("expect") or c["expect"] in out)
            results.append({"id": c.get("id"), "what": c.get("what"), "result": "PASS" if ok else "FAIL",
                            "exit": r.returncode, "tail": "" if ok else out[-1200:]})
        except subprocess.TimeoutExpired:
            results.append({"id": c.get("id"), "what": c.get("what"), "result": "FAIL",
                            "tail": f"timed out after {timeout}s"})
    fails = [r for r in results if r["result"] == "FAIL"]
    _log(root, slug, pid, "check:script", f"{sum(r['result'] == 'PASS' for r in results)} pass, {len(fails)} fail")
    return {"project": pid, "results": results, "failed": [r["id"] for r in fails],
            "tutor_checks": [r["id"] for r in results if r["result"] == "TUTOR"],
            "ask": [r["id"] for r in results if r["result"] == "ASK"]}


# ---------------------------------------------------------------- chaos

def chaos(root: Path, slug: str, pid: str) -> Path:
    """Copy a working build to <pid>-chaos-<n>. The tutor then edits the copy and fills the faults file."""
    src = build_dir(root, slug, pid)
    if not src.exists():
        raise SystemExit(f"No build folder: {src}")
    n = 1
    while (src.parent / f"{pid}-chaos-{n}").exists():
        n += 1
    dst = src.parent / f"{pid}-chaos-{n}"
    shutil.copytree(src, dst, ignore=SKIP_COPY)
    write_json(dst / ".deepend-chaos.json", {"project": pid, "run": n, "faults": [],
                                             "note": "Tutor only. The learner must not open this file."})
    _log(root, slug, pid, "chaos:copy", str(dst))
    return dst


# ---------------------------------------------------------------- knowledge base

SECTIONS = {"my_words": "## What it is (my words)", "when": "## When I use it",
            "failure": "## How it fails", "used": "## Where I used it", "source": "## Source"}


# Spaced review: days until the next review after 0, 1, 2, and 3 correct reviews in a row.
REVIEW_DAYS = [1, 3, 7, 21]
REVIEW_HEADING = "## Reviews"


def _date_plus(days: int) -> str:
    import datetime as dt
    from .store import now
    return (now() + dt.timedelta(days=days)).strftime("%Y-%m-%d")


def _kb_new(concept: str) -> str:
    from .store import today as _today
    today = _today()
    return (f"---\nconcept: {concept}\nstatus: learning\ncourses: []\nprojects: []\nfirst_seen: {today}\n"
            f"mastered_on:\nquiz_score:\nreview_step: 0\nnext_review: {_date_plus(REVIEW_DAYS[0])}\n---\n\n"
            f"# {concept}\n\n" +
            "\n\n".join(f"{h}\n" for h in (SECTIONS["failure"], SECTIONS["my_words"], SECTIONS["when"],
                                           SECTIONS["used"], SECTIONS["source"])) + "\n")


def _set_front(text: str, key: str, value: str) -> str:
    if re.search(rf"^{key}:.*$", text, re.M):
        return re.sub(rf"^{key}:.*$", f"{key}: {value}", text, count=1, flags=re.M)
    return text.replace("---\n", f"---\n{key}: {value}\n", 1)


def _add_to_list(text: str, key: str, item: str) -> str:
    m = re.search(rf"^{key}:\s*\[(.*?)\]\s*$", text, re.M)
    items = [x.strip() for x in (m.group(1).split(",") if m else []) if x.strip()]
    if item and item not in items:
        items.append(item)
    return _set_front(text, key, "[" + ", ".join(items) + "]")


def _add_bullet(text: str, heading: str, line: str, replace: bool = False) -> str:
    if heading not in text:
        text = text.rstrip() + f"\n\n{heading}\n"
    head, rest = text.split(heading, 1)
    nxt = re.search(r"\n## ", rest)
    body, tail = (rest[:nxt.start()], rest[nxt.start():]) if nxt else (rest, "")
    bullets = [] if replace else [b for b in body.strip().splitlines() if b.strip()]
    new = f"- {line.strip()}"
    if new not in bullets:
        bullets.append(new)
    return head + heading + "\n" + "\n".join(bullets) + "\n" + tail


def kb_add(root: Path, concept: str, course: str = "", project: str = "", failure: str = "",
           my_words: str = "", when: str = "", used: str = "", source: str = "",
           status: str = "", quiz_score: str = "") -> Path:
    """Create or update kb/<concept>.md. Only the given fields change."""
    concept = concept.strip().lower()
    path = root / "kb" / f"{slugify(concept)}.md"
    text = path.read_text(encoding="utf-8") if path.exists() else _kb_new(concept)
    if course:
        text = _add_to_list(text, "courses", course)
    if project:
        text = _add_to_list(text, "projects", project)
    if failure:
        text = _add_bullet(text, SECTIONS["failure"], failure)
    if my_words:
        text = _add_bullet(text, SECTIONS["my_words"], my_words, replace=True)
    if when:
        text = _add_bullet(text, SECTIONS["when"], when)
    if used:
        text = _add_bullet(text, SECTIONS["used"], used)
    if source:
        text = _add_bullet(text, SECTIONS["source"], source)
    if quiz_score:
        text = _set_front(text, "quiz_score", quiz_score)
    if status == "learning" and _front(text, "status") == "mastered":
        status = None          # kb add never takes mastery away; only a wrong review answer can (kb_result)
    if status in ("mastered", "learning"):
        from .store import today as _today
        text = _set_front(text, "status", status)
        text = _set_front(text, "mastered_on", _today() if status == "mastered" else "")
    write_text(path, text)
    return path


def _front(text: str, key: str) -> str:
    m = re.search(rf"^{key}:\s*(.*)$", text, re.M)
    return m.group(1).split("#")[0].strip() if m else ""


def kb_due(root: Path, limit: int = 0) -> list[dict]:
    """Concepts that are due for a spaced review today, the oldest date first.
    An older note without a review date is due one day after it was first seen."""
    from .store import today as _today
    today = _today()
    out = []
    for e in kb_entries(root):
        text = e["file"].read_text(encoding="utf-8")
        nxt = _front(text, "next_review")
        step = _front(text, "review_step")
        if not nxt and step == "":            # an older note: review from the day after first_seen
            first = _front(text, "first_seen")
            nxt = first if first and first < today else ""
        if nxt and nxt <= today:
            out.append({"concept": e["concept"], "file": str(e["file"]), "projects": e["projects"],
                        "status": e["status"], "next_review": nxt, "review_step": int(step or 0)})
    out.sort(key=lambda x: (x["next_review"], x["concept"]))
    return out[:limit] if limit else out


def kb_result(root: Path, concept: str, correct: bool) -> dict:
    """Record one review answer. Correct: the next review comes later (1, 3, 7, 21 days). A correct answer on a
    later day than the first time makes the concept 'mastered'. Wrong: back to learning, review tomorrow."""
    from .store import today as _today
    today = _today()
    path = root / "kb" / f"{slugify(concept.strip().lower())}.md"
    if not path.exists():
        raise SystemExit(f"No knowledge base note for '{concept}'. Use: deepend kb add \"{concept}\" first.")
    text = path.read_text(encoding="utf-8")
    try:
        step = int(_front(text, "review_step") or 0)
    except ValueError:
        step = 0
    first = _front(text, "first_seen") or today
    if correct:
        step += 1
        nxt = _date_plus(REVIEW_DAYS[step]) if step < len(REVIEW_DAYS) else ""
        if first < today and _front(text, "status") != "mastered":
            text = _set_front(text, "status", "mastered")
            text = _set_front(text, "mastered_on", today)
    else:
        step = 0
        nxt = _date_plus(REVIEW_DAYS[0])
        text = _set_front(text, "status", "learning")
        text = _set_front(text, "mastered_on", "")
    text = _set_front(text, "review_step", str(step))
    text = _set_front(text, "next_review", nxt)
    text = _add_bullet(text, REVIEW_HEADING, f"{today}: {'correct' if correct else 'wrong'}")
    write_text(path, text)
    return {"concept": _front(text, "concept") or concept, "status": _front(text, "status"),
            "review_step": step, "next_review": nxt or "none (all reviews done)"}


def _learner_file(root: Path):
    from .store import state_dir
    for p in (root / "learner.md", state_dir() / "learner.md"):
        if p.exists():
            return p
    return None


def session_minutes(root: Path) -> int:
    """'Time per session (minutes)' from learner.md, or 30."""
    p = _learner_file(root)
    if p:
        m = re.search(r"Time per session[^:]*:\s*(\d+)", p.read_text(encoding="utf-8"))
        if m:
            return max(5, int(m.group(1)))
    return 30


SESSION_GAP_S = 2 * 3600   # a pause longer than this starts a new session
DEFAULT_STEP_MIN = 5       # minutes for a logged step that does not say its minutes


def resume_point(root: Path, slug: str, start_session: bool = True) -> dict:
    """Where the learner stopped, the session clock, and what is due. With start_session, a call after a long
    pause logs 'session:start', so the clock starts again."""
    import datetime as dt
    from .store import now
    st = load_state(root, slug)
    events = st.get("events", [])
    t_now = now()

    def ts(e):
        try:
            return dt.datetime.strptime(e.get("t", ""), "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            return None

    def is_step(e):
        return str(e.get("kind", "")).startswith("step")

    current = None
    for e in reversed(events):
        pid = e.get("project")
        if pid and status_of(st, pid) == "in_progress":
            current = pid
            break
    if not current:
        current = next((pid for pid, v in st["projects"].items() if v.get("status") == "in_progress"), None)
    if not current:   # work without a status: steps, notes, or hints mean the project was started
        current = next((e.get("project") for e in reversed(events)
                        if e.get("project") and e.get("kind") != "session:start"
                        and status_of(st, e["project"]) not in ("done", "skipped")), None)
    proj = next((p for p in projects(root, slug) if p["id"] == current), None) if current else None
    if not proj:
        proj = next_project(root, slug)
    pid = proj["id"] if proj else None

    last_t = next((ts(e) for e in reversed(events) if ts(e)), None)

    def gap_start(evs):   # the time of the first event after the last pause longer than SESSION_GAP_S
        times = sorted(t for t in (ts(e) for e in evs) if t)
        s = times[0] if times else None
        for a, b in zip(times, times[1:]):
            if (b - a).total_seconds() > SESSION_GAP_S:
                s = b
        return s
    starts = [e for e in events if e.get("kind") == "session:start"]
    paused = not last_t or (t_now - last_t).total_seconds() > SESSION_GAP_S
    g = None if paused else gap_start(events)
    # A new session: a long pause now, or events after a long pause (logged before this call) with no
    # session:start among them. The second case is the bug from the user test: an event on day 2 came first.
    new_session = paused or not starts or not any(ts(e) and ts(e) >= g for e in starts)
    if new_session and start_session:
        _log(root, slug, pid, "session:start", "")
        events = load_state(root, slug).get("events", [])
    start = (t_now if paused else g) if (start_session or not new_session) else None
    since = [e for e in events if start and ts(e) and ts(e) >= start]
    wall = (t_now - start).total_seconds() / 60 if start else 0.0
    def step_minutes(e):   # "(8 min)" in the detail, else a usual small step of 5 minutes
        m = re.search(r"\((\d+)\s*min", e.get("detail", ""))
        return int(m.group(1)) if m else DEFAULT_STEP_MIN

    planned = sum(step_minutes(e) for e in since if is_step(e))
    minutes = round(max(wall, planned))
    limit = session_minutes(root)
    steps = [e for e in events if e.get("project") == pid and is_step(e)]
    work = [e for e in events if e.get("project") == pid and e.get("kind") not in ("session:start",)]
    files = []
    if pid:
        bd = build_dir(root, slug, pid)
        if bd.is_dir():
            files = sorted(str(f.relative_to(bd)) for f in bd.rglob("*")
                           if f.is_file() and f.name != "README.md" and not f.name.startswith("."))[:20]
    learner = _learner_file(root)
    spec = course_dir(root, slug) / "projects" / (pid or "-") / "spec.md"
    return {
        "course": slug,
        "project": pid, "title": proj.get("title") if proj else None,
        "status": (("in_progress" if (work or files) and status_of(st, pid) == "not_started" else status_of(st, pid))
                   if pid else "course complete"),
        "steps_done": len(steps),
        "has_work": bool(steps or work or files),
        "project_files": files,
        "last_step": steps[-1]["detail"] if steps else None,
        "new_session": new_session,
        "last_active": last_t.strftime("%Y-%m-%d %H:%M") if last_t else None,
        "session_minutes_used": minutes,
        "computer": {"Darwin": "Mac", "Windows": "Windows"}.get(__import__("platform").system(), "Linux"),
        "session_minutes": limit,
        "minutes_left": max(0, limit - minutes),
        "break_due": minutes >= 0.8 * limit,
        "reviews_due": len(kb_due(root)),
        "learner_changed_after_spec": bool(learner and spec.exists()
                                          and learner.stat().st_mtime > spec.stat().st_mtime),
    }


def kb_entries(root: Path) -> list[dict]:
    out = []
    for p in sorted((root / "kb").glob("*.md")):
        if p.name.startswith("_"):
            continue
        text = p.read_text(encoding="utf-8")
        def front(k):
            m = re.search(rf"^{k}:\s*(.*)$", text, re.M)
            return m.group(1).strip() if m else ""
        def items(k):
            v = front(k)
            return [x.strip() for x in v.strip("[]").split(",") if x.strip()]
        def section(h):
            if h not in text:
                return []
            rest = text.split(h, 1)[1]
            nxt = re.search(r"\n## ", rest)
            body = rest[:nxt.start()] if nxt else rest
            return [b[2:].strip() for b in body.strip().splitlines() if b.startswith("- ")]
        out.append({"file": p, "concept": front("concept") or p.stem,
                    "status": (front("status") or "learning").split("#")[0].strip(),
                    "courses": items("courses"), "projects": items("projects"),
                    "failures": section(SECTIONS["failure"]), "my_words": section(SECTIONS["my_words"]),
                    "sources": section(SECTIONS["source"]),
                    "body": text.split("---", 2)[2].strip() if text.startswith("---") else text})
    return out


# ---------------------------------------------------------------- publish (one repository per project)

SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|xox[bp]-[A-Za-z0-9-]{20,}|"
                       r"(?i:api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{12,}['\"])")
GITIGNORE = ".env\n.env.*\n*.key\nnode_modules/\n.venv/\nvenv/\n__pycache__/\n.DS_Store\n.deepend-chaos.json\n"


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def scan_secrets(folder: Path) -> list[str]:
    hits = []
    for p in folder.rglob("*"):
        if not p.is_file() or any(part in (".git", "node_modules", ".venv") for part in p.parts):
            continue
        if p.name in (".env",) or p.name.startswith(".env."):
            hits.append(f"{p.relative_to(folder)}: .env file")
            continue
        if p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for m in SECRET_RE.finditer(text):
            hits.append(f"{p.relative_to(folder)}: {m.group(0)[:12]}...")
    return hits


def repo_name(slug: str, project: dict) -> str:
    course = slugify(slug, 30)
    return slugify(f"{course}-{project['id']}-{project.get('title', '')}", 90)


def portfolio_readme(root: Path, slug: str, project: dict) -> str:
    course = read_json(course_dir(root, slug) / "course.json", {})
    st = load_state(root, slug)
    events = [e for e in st.get("events", []) if e.get("project") == project["id"]]
    quiz = next((e["kind"].split(":", 1)[1] for e in reversed(events) if e["kind"].startswith("quiz:")), "")
    chaos_fixed = any(e["kind"] == "chaos:fixed" for e in events)
    lines = [f"# {project.get('title', project['id'])}", "",
             f"> {project.get('goal', '')}", "",
             f"- **Course:** {course.get('title', slug)}",
             f"- **Type:** {project.get('type', 'build')} · **Origin:** {project.get('origin', 'course')}",
             f"- **Concepts:** {', '.join(project.get('concepts', []))}"]
    if quiz:
        lines.append(f"- **Quiz:** {quiz}")
    if chaos_fixed:
        lines.append("- **Chaos test:** passed (found and fixed hidden faults)")
    lines += ["", "Built with [deepend](https://github.com/rakshanNagesh19205/deepend): build first, learn as you go.", ""]
    return "\n".join(lines)


def publish(root: Path, slug: str, pid: str, public: bool = False, dry_run: bool = False) -> str:
    plist = {p["id"]: p for p in projects(root, slug)}
    if pid not in plist:
        raise SystemExit(f"Unknown project {pid}")
    project = plist[pid]
    if project.get("type") == "gap" and project.get("gap_for"):  # gap projects live inside the parent repo
        parent = project["gap_for"]
        dst = build_dir(root, slug, parent) / "gaps" / pid
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(build_dir(root, slug, pid), dst, ignore=SKIP_COPY)
        return publish(root, slug, parent, public=public, dry_run=dry_run)
    folder = build_dir(root, slug, pid)
    if not folder.exists():
        raise SystemExit(f"No build folder: {folder}")
    hits = scan_secrets(folder)
    if hits:
        raise SystemExit("Stopped: possible secrets found. Remove them, then run publish again:\n  "
                         + "\n  ".join(hits[:10]))
    if not (folder / ".gitignore").exists():
        write_text(folder / ".gitignore", GITIGNORE)
    readme = folder / "README.md"
    if not readme.exists() or "Built with [deepend]" not in readme.read_text(encoding="utf-8"):
        old = readme.read_text(encoding="utf-8") if readme.exists() else ""
        write_text(readme, portfolio_readme(root, slug, project) + ("\n---\n\n" + old if old else ""))
    name = repo_name(slug, project)
    if dry_run:
        return f"(dry run) would publish {folder} as {name} ({'public' if public else 'private'})"
    if not shutil.which("gh"):
        raise SystemExit("GitHub CLI 'gh' is not installed. Install it, then run: gh auth login")
    if _run(["gh", "auth", "status"], folder).returncode != 0:
        raise SystemExit("Not signed in to GitHub. Run: gh auth login")
    if not (folder / ".git").exists():
        _run(["git", "init", "-b", "main"], folder)
    _run(["git", "add", "-A"], folder)
    _run(["git", "commit", "-m", f"{pid}: {project.get('title', '')}"], folder)
    st = load_state(root, slug)
    url = st["projects"].get(pid, {}).get("repo", "")
    if not url:
        r = _run(["gh", "repo", "create", name, "--public" if public else "--private",
                  "--source", ".", "--remote", "origin", "--push",
                  "--description", (project.get("goal") or "")[:300]], folder)
        if r.returncode != 0 and "already exists" not in (r.stderr or ""):
            raise SystemExit(f"gh repo create failed:\n{r.stderr[-800:]}")
        url = _run(["gh", "repo", "view", name, "--json", "url", "-q", ".url"], folder).stdout.strip()
    else:
        r = _run(["git", "push", "-u", "origin", "main"], folder)
        if r.returncode != 0:
            raise SystemExit(f"git push failed:\n{r.stderr[-800:]}")
    st["projects"].setdefault(pid, {})["repo"] = url
    save_state(root, slug, st)
    _log(root, slug, pid, "publish", url)
    return url


# ---------------------------------------------------------------- notion render

IDS_FILE = "notion_ids.json"


def _ids_path(root: Path) -> Path:
    from .store import data_dir
    return data_dir(root) / IDS_FILE


def notion_ids(root: Path) -> dict:
    """Notion page ids for this course folder. The "Deepend Learning" page id is shared by all course folders."""
    from .store import state_dir
    ids = read_json(_ids_path(root), {"root": "", "courses": {}, "hashes": {}})
    if not ids.get("root"):
        ids["root"] = (read_json(state_dir() / "notion_root.json", {}) or {}).get("root", "")
    return ids


def set_notion_id(root: Path, key: str, page_id: str) -> None:
    """key examples: root · <course>.dashboard · <course>.projects_db · <course>.project.p01 · <course>.note.<concept>"""
    ids = notion_ids(root)
    if key == "root":
        ids["root"] = page_id
    else:
        course, rest = key.split(".", 1)
        c = ids["courses"].setdefault(course, {"projects": {}, "notes": {}})
        if rest.startswith("project."):
            c["projects"][rest.split(".", 1)[1]] = page_id
        elif rest.startswith("note."):
            c["notes"][rest.split(".", 1)[1]] = page_id
        else:
            c[rest] = page_id
    write_json(_ids_path(root), ids)
    if ids.get("root"):
        from .store import state_dir
        write_json(state_dir() / "notion_root.json", {"root": ids["root"]})


def _course_pages(root: Path, slug: str) -> dict:
    course = read_json(course_dir(root, slug) / "course.json", {})
    st = load_state(root, slug)
    plist = projects(root, slug)
    main = [p for p in plist if p.get("type") != "gap"]
    done = [p for p in main if status_of(st, p["id"]) in ("done", "skipped")]
    nxt = next_project(root, slug)
    kb = [k for k in kb_entries(root) if slug in k["courses"]]
    mastered = [k for k in kb if k["status"] == "mastered"]
    learning = [k for k in kb if k["status"] != "mastered"]
    events = st.get("events", [])

    def hints(pid):
        return sum(1 for e in events if e.get("project") == pid and (e["kind"].startswith("hint:") or e["kind"] == "skip"))

    def quiz(pid):
        q = [e["kind"].split(":", 1)[1] for e in events if e.get("project") == pid and e["kind"].startswith("quiz:")]
        return q[-1] if q else ""

    cap = next((p for p in plist if p["id"] == "cap"), None)
    if not plist:  # set up at /deepend:add, before the plan exists
        n_lec = sum(1 for ch in course.get("chapters", []) for _ in ch.get("lectures", []))
        n_read = len(list((course_dir(root, slug) / "lectures").glob("L*.json"))) \
            if (course_dir(root, slug) / "lectures").exists() else 0
        next_line = f"Next: preparing the course ({n_read}/{n_lec} lectures read). It continues by itself."
    elif nxt:
        next_line = (f"Next: /deepend:learn {slug} {nxt['id']} — {nxt['title']} "
                     f"(about {nxt.get('estimate_minutes', 60)} min)")
    else:
        next_line = "Next: pick a new course. This one is complete."
    # Dashboard
    dash = [f"> {next_line}", "", f"## {course.get('title', slug)}",
            f"{bar(len(done), len(main))}  {len(done)} of {len(main)} projects · capstone "
            f"{ICON.get(status_of(st, 'cap'), '⏳') if cap else '—'}"]
    if nxt:
        dash.append(f"**Now:** {ICON.get(nxt['status'], '⏳')} {nxt['id']} {nxt['title']} — {nxt['status'].replace('_', ' ')}")
    dash += ["", "## Projects", "| # | Project | Status | Repo |", "|---|---|---|---|"]
    ids = [p["id"] for p in main]
    centre = ids.index(nxt["id"]) if nxt and nxt["id"] in ids else len(ids) - 1
    window = main[max(0, centre - 2): centre + 3]
    for p in window:
        repo = st["projects"].get(p["id"], {}).get("repo", "")
        dash.append(f"| {p['id']} | {p['title'][:40]} | {ICON.get(status_of(st, p['id']), '⏳')} | "
                    f"{f'[code]({repo})' if repo else '—'} |")
    if len(main) > len(window):
        dash.append(f"\nLater ({len(main) - len(window)}): see the Projects database.")
    dash += ["", "## Concepts", f"✅ **{len(mastered)} mastered** · 🔁 **{len(learning)} to review**"]

    # Project rows (database) with short bodies
    rows = []
    for p in plist:
        s = status_of(st, p["id"])
        repo = st["projects"].get(p["id"], {}).get("repo", "")
        spec = course_dir(root, slug) / "projects" / p["id"] / "spec.md"
        what = ""
        if spec.exists():
            m = re.search(r"## What you build\s*\n(.*?)(\n## |\Z)", spec.read_text(encoding="utf-8"), re.S)
            what = (m.group(1).strip() if m else "")[:600]
        fails = [k["failures"][-1] for k in kb if p["id"] in k["projects"] and k["failures"]][:3]
        body = [f"> {ICON.get(s, '⏳')} {s.replace('_', ' ')} · {p.get('type', 'build')} · {p.get('origin', 'course')}",
                "", "## What I built", what or p.get("goal", ""), "", "## What broke (and the fix)"]
        body += [f"- {f}" for f in fails] or ["- Nothing recorded yet."]
        if repo:
            body += ["", f"[Code on GitHub]({repo})"]
        rows.append({"key": f"{slug}.project.{p['id']}", "title": f"{p['id']} {p['title']}",
                     "properties": {"Status": s.replace("_", " "), "Type": p.get("type", "build"),
                                    "Origin": p.get("origin", "course"), "Quiz": quiz(p["id"]),
                                    "Hints": hints(p["id"]), "Repo": repo or None,
                                    "Concepts": p.get("concepts", [])[:8]},
                     "markdown": "\n".join(body)})
    # Notes (database)
    notes = [{"key": f"{slug}.note.{slugify(k['concept'])}", "title": k["concept"],
              "properties": {"Status": k["status"], "Projects": k["projects"]},
              "markdown": k["body"]} for k in kb]
    # Review page
    open_items = [k for k in learning]
    review = [f"> Next: review **{open_items[0]['concept']}** (10 min)" if open_items else "> Next: nothing to review. 🎉",
              "", "## Do now"]
    for k in open_items[:5]:
        why = (k["failures"][-1] if k["failures"] else "not mastered yet")[:60]
        src = k["sources"][0] if k["sources"] else ""
        review.append(f"- [ ] 🔁 **{k['concept']}** — {why}" + (f" — {src}" if src else ""))
    if len(open_items) > 5:
        review += ["", f"## Later ({len(open_items) - 5})"] + [f"- [ ] 🔁 {k['concept']}" for k in open_items[5:]]
    review += ["", "## Done"] + [f"- [x] ✅ {k['concept']}" for k in mastered[-10:]]
    return {"title": course.get("title", slug), "dashboard": "\n".join(dash), "rows": rows, "notes": notes,
            "review": "\n".join(review), "summary": f"{bar(len(done), len(main))} {len(done)}/{len(main)}",
            "next": next_line}


def _h(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def notion_render(root: Path, only_changed: bool = True, lessons: list[str] | None = None) -> dict:
    """Render every page to <home>/notion/ and return a short to-do list for the tutor.
    The tutor only pushes pages listed in 'todo', so unchanged pages cost no tokens.
    A lesson goes to Notion when its module is done (the check mark), when it is in Notion already, or when
    `lessons` names it (the "Sync to Notion" button on a page that is not done yet)."""
    from .store import data_dir
    out_dir = data_dir(root) / "notion"
    ids = notion_ids(root)
    todo, pages = [], []
    root_lines = ["> Next: open a course dashboard below.", "", "## Courses"]
    for slug in list_courses(root):
        cp = _course_pages(root, slug)
        root_lines.append(f"- **{cp['title']}** — {cp['summary']} — {cp['next'].replace('Next: ', '')}")
        cids = ids["courses"].get(slug, {"projects": {}, "notes": {}})
        pages.append({"key": f"{slug}.dashboard", "kind": "page", "parent": "root",
                      "title": f"{cp['title']} — Dashboard", "markdown": cp["dashboard"], "id": cids.get("dashboard", "")})
        pages.append({"key": f"{slug}.projects_db", "kind": "database", "parent": f"{slug}.dashboard",
                      "title": "Projects", "id": cids.get("projects_db", ""),
                      "schema": {"Name": "title", "Status": "select", "Type": "select", "Origin": "select",
                                 "Quiz": "rich_text", "Hints": "number", "Repo": "url", "Concepts": "multi_select"}})
        pages.append({"key": f"{slug}.notes_db", "kind": "database", "parent": f"{slug}.dashboard",
                      "title": "Notes", "id": cids.get("notes_db", ""),
                      "schema": {"Name": "title", "Status": "select", "Projects": "multi_select"}})
        pages.append({"key": f"{slug}.review", "kind": "page", "parent": f"{slug}.dashboard",
                      "title": "Review", "markdown": cp["review"], "id": cids.get("review", "")})
        for r in cp["rows"]:
            pages.append({**r, "kind": "row", "parent": f"{slug}.projects_db",
                          "id": cids["projects"].get(r["key"].split(".")[-1], "")})
        for n in cp["notes"]:
            pages.append({**n, "kind": "row", "parent": f"{slug}.notes_db",
                          "id": cids["notes"].get(n["key"].split(".")[-1], "")})
        ldir = course_dir(root, slug) / "lessons"   # the reading pages: the same Markdown as the HTML pages
        done = {k for k, v in load_state(root, slug).get("modules", {}).items() if v.get("status") == "done"}
        for f in sorted(ldir.glob("m[0-9][0-9].md")) if ldir.exists() else []:
            if f.stem not in done and not cids.get(f"lesson.{f.stem}") and f.stem not in (lessons or []):
                continue
            text = f.read_text(encoding="utf-8")
            title = text.splitlines()[0].lstrip("# ").strip() if text.strip() else f.stem
            pages.append({"key": f"{slug}.lesson.{f.stem}", "kind": "page", "parent": f"{slug}.dashboard",
                          "title": f"Lesson {int(f.stem[1:])}: {title}" if f.stem != "m00" else "Setup",
                          "markdown": text.split("\n", 1)[1].strip() if "\n" in text else text,
                          "id": cids.get(f"lesson.{f.stem}", "")})
    pages.insert(0, {"key": "root", "kind": "page", "parent": "workspace", "title": "Deepend Learning",
                     "markdown": "\n".join(root_lines), "id": ids.get("root", "")})
    for p in pages:
        content = json.dumps({k: p.get(k) for k in ("title", "markdown", "properties", "schema")}, sort_keys=True)
        p["hash"] = _h(content)
        if p.get("markdown") is not None:
            fname = re.sub(r"[^a-zA-Z0-9_.-]", "_", p["key"]) + ".md"
            write_text(out_dir / fname, p["markdown"] + "\n")
            p["file"] = str(out_dir / fname)
        changed = ids.get("hashes", {}).get(p["key"]) != p["hash"]
        if not p["id"] or changed or not only_changed:
            todo.append({k: p.get(k) for k in ("key", "kind", "parent", "title", "id", "file", "properties", "schema")
                         if p.get(k) not in (None, "", {}, [])} | {"action": "update" if p["id"] else "create"})
    write_json(out_dir / "pages.json", pages)
    # local mirrors, same layout as Notion
    write_text(root / "progress.md", "\n\n".join(p["markdown"] for p in pages if p["key"].endswith(".dashboard")
                                                 or p["key"] == "root") + "\n")
    write_text(root / "review.md", "\n\n".join(p["markdown"] for p in pages if p["key"].endswith(".review")) + "\n")
    return {"todo": todo, "unchanged": len(pages) - len(todo), "pages_file": str(out_dir / "pages.json")}


def notion_mark_synced(root: Path, keys: list[str] | None = None) -> int:
    """Record that pages were pushed, so the next render skips them while they stay the same."""
    from .store import data_dir
    pages = read_json(data_dir(root) / "notion" / "pages.json", [])
    ids = notion_ids(root)
    ids.setdefault("hashes", {})
    n = 0
    for p in pages:
        if keys and p["key"] not in keys:
            continue
        ids["hashes"][p["key"]] = p["hash"]
        n += 1
    write_json(_ids_path(root), ids)
    if ids.get("root"):
        from .store import state_dir
        write_json(state_dir() / "notion_root.json", {"root": ids["root"]})
    return n
