"""MCP server: gives Claude Code search over every prepared course, plus project and progress tools.

Run: deepend mcp            (stdio; Claude Code starts it from .mcp.json)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from . import index as idx
from .captions import fmt_ts
from .pipeline import known_concepts, load_digests
from .store import (course_dir, home, iter_lectures, list_courses, load_state, log_event as _log,
                    read_json, resolve_course, save_state, write_json, write_text)

STATUSES = ["not_started", "in_progress", "built", "quizzed", "chaos_passed", "done", "skipped"]

ROOT: Path = home()
_START: str | None = None   # where to look for the workspace again if there was none at start


def _refresh() -> None:
    """The session may start in a folder that becomes a workspace later (/deepend:add runs deepend init).
    Look again when the current ROOT is not a workspace."""
    global ROOT
    from .store import is_workspace
    if not is_workspace(ROOT):
        ROOT = home(_START)


# Kept short on purpose: this text is in context in every session. The rules (citations, hints, the solution
# file) live in one place, the deepend:tutor skill, so the two can never disagree.
server = _Server("deepend", instructions=(
    "deepend: build-first courses. Before you answer a learner with these tools, follow the deepend:tutor skill "
    "(how to cite the course, the hint ladder, and the rule that the solution file is never shown)."))


def _course(name: str | None) -> str:
    """The course to work on. A name that is not in this folder is found in any course folder on this computer;
    the session then works in that course's folder (it stays the active course for later calls)."""
    global ROOT
    _refresh()
    from .store import is_workspace, locate
    if is_workspace(ROOT) and list_courses(ROOT):
        try:
            return resolve_course(ROOT, name or None)
        except SystemExit:
            if not name:
                raise
    hit = locate(name)
    if hit:
        ROOT = hit[0]
        return hit[1]
    from . import library
    names = ", ".join(c["slug"] for c in library.courses()) or "none yet (use /deepend:add)"
    raise SystemExit(f"Name a course. Your courses: {names}")


def _secs(ts: str | None) -> float | None:
    if not ts:
        return None
    parts = [int(x) for x in re.findall(r"\d+", ts)]
    if not parts:
        return None
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts[-3:]
    return h * 3600 + m * 60 + s


@server.tool(name="list_courses")
def list_courses_tool() -> str:
    """List prepared courses with lecture and project counts and progress. In a folder without a course, it lists
    every course folder on this computer instead, with the command that opens it."""
    _refresh()
    if not list_courses(ROOT):
        from . import library
        items = library.courses()
        return json.dumps({"note": "These are all your courses, newest first. Ask the learner which one to work on, "
                                   "then pass its name as `course` to the other deepend tools. The work continues "
                                   "in this session; deepend finds the course folder by itself.",
                           "courses": [{"name": c["slug"], "title": c["title"], "folder": c["folder"],
                                        "projects_done": c["done"], "projects": c["projects"],
                                        "prepared": c["ready"]} for c in items]}, indent=1)
    out = []
    for slug in list_courses(ROOT):
        c = read_json(course_dir(ROOT, slug) / "course.json")
        pl = read_json(course_dir(ROOT, slug) / "projects.json", {"projects": []})
        st = load_state(ROOT, slug)["projects"]
        done = sum(1 for p in pl["projects"] if st.get(p["id"], {}).get("status") == "done")
        out.append({"course": slug, "title": c["title"], "source": c["source"],
                    "lectures": sum(1 for _ in iter_lectures(c)), "projects": len(pl["projects"]),
                    "projects_done": done, "indexed": (course_dir(ROOT, slug) / "index.json").exists()})
    return json.dumps(out, indent=1)


@server.tool()
def course_outline(course: str = "") -> str:
    """Chapters and lectures (ID, title, minutes, summary) and the project each lecture belongs to."""
    slug = _course(course)
    c = read_json(course_dir(ROOT, slug) / "course.json")
    dg = load_digests(ROOT, slug)
    pl = read_json(course_dir(ROOT, slug) / "projects.json", {"projects": []})
    owner = {l: p["id"] for p in pl["projects"] for l in p["lectures"]}
    lines = [f"# {c['title']} ({slug})"]
    for ch in c["chapters"]:
        lines.append(f"\n## {ch['title']}")
        for lec in ch["lectures"]:
            d = dg.get(lec["id"], {})
            summ = "; ".join(d.get("summary", [])[:3])
            lines.append(f"- {lec['id']} [{owner.get(lec['id'], '-')}] {lec['title']} "
                         f"({round((lec.get('duration') or 0) / 60)}m) {('— ' + summ) if summ else ''}")
    return "\n".join(lines)


@server.tool()
def search_course(query: str, course: str = "", k: int = 6) -> str:
    """Keyword search over corrected transcripts. Empty course = search all courses.
    Each hit has the course, the lesson (ID and title), the time, and a link. To the learner, cite the lesson
    title and the time with the link, never the ID (see the deepend:tutor skill)."""
    slug = _course(course) if course else None
    hits = idx.search(ROOT, query, slug, max(1, min(int(k), 20)))
    return json.dumps(hits, indent=1) if hits else "No hits. Try other keywords, or call course_outline."


@server.tool()
def get_transcript(course: str, lecture: str, start: str = "", end: str = "") -> str:
    """Corrected transcript of one lecture (ID like L017). Optional start/end as mm:ss to get a window."""
    slug = _course(course)
    d = load_digests(ROOT, slug).get(lecture.upper())
    if not d:
        return f"No digest for {lecture}. Run 'deepend prepare {slug}'."
    text = d.get("corrected") or ""
    s, e = _secs(start), _secs(end)
    if s is not None or e is not None:
        pieces = idx._split_marked(text)
        text = "\n".join(f"[{fmt_ts(t)}] {p}" for t, p in pieces
                         if (s is None or t >= s - 30) and (e is None or t <= e))
    head = f"{d['id']} {d['title']} — {d.get('url', '')}\nCaption type: {d.get('caption_source')}\n"
    low = [c for c in d.get("corrections", []) if c.get("confidence") == "low"]
    if low:
        head += "Low-confidence fixes: " + "; ".join(f"{c['at']} '{c['original']}'->'{c['fixed']}'" for c in low) + "\n"
    return head + "\n" + text


def _projects(slug: str) -> dict:
    return read_json(course_dir(ROOT, slug) / "projects.json", {"projects": []})


@server.tool()
def list_projects(course: str = "") -> str:
    """Projects in order, with status, prereqs, concepts, and lecture IDs."""
    slug = _course(course)
    st = load_state(ROOT, slug)["projects"]
    rows = []
    for p in _projects(slug)["projects"]:
        rows.append({**{k: p.get(k) for k in ("id", "title", "type", "origin", "goal", "concepts", "prereqs",
                                               "lectures", "estimate_minutes", "gap_for")},
                     "status": st.get(p["id"], {}).get("status", "not_started")})
    return json.dumps(rows, indent=1)


@server.tool()
def next_project(course: str = "") -> str:
    """Pick the next project: first one not done whose prereqs are done.
    Flags projects whose concepts are all in the knowledge base (the learner can test out).
    origin 'invented' means the task is not from the instructor: say so, and check answers against docs."""
    slug = _course(course)
    st = load_state(ROOT, slug)["projects"]
    known = set(known_concepts(ROOT))
    done = {pid for pid, v in st.items() if v.get("status") in ("done", "skipped")}
    for p in _projects(slug)["projects"]:
        status = st.get(p["id"], {}).get("status", "not_started")
        if status in ("done", "skipped"):
            continue
        if all(x in done for x in p.get("prereqs", [])):
            all_known = bool(p.get("concepts")) and all(c.lower() in known for c in p["concepts"])
            return json.dumps({**p, "status": status, "can_test_out": all_known}, indent=1)
    return "All projects are done."


@server.tool()
def get_project(course: str, project_id: str, part: str = "spec") -> str:
    """Project material. part = spec | reading | checks | solution | all.
    'solution' is TUTOR ONLY: use it to grade, to build hints, and to plan chaos faults."""
    slug = _course(course)
    pdir = course_dir(ROOT, slug) / "projects" / project_id
    if not pdir.exists():
        if any(p["id"] == project_id for p in _projects(slug)["projects"]):
            return (f"The spec for {project_id} does not exist yet (specs are written just in time). "
                    f"Run: deepend spec {slug} {project_id}")
        return f"Project {project_id} not found. Call list_projects."
    files = {"spec": "spec.md", "reading": "read.md", "checks": "checks.json", "solution": ".solution.md"}
    parts = list(files) if part == "all" else [part]
    out = []
    for name in parts:
        f = pdir / files.get(name, "")
        if f.is_file():
            label = " (TUTOR ONLY — do not show the learner)" if name == "solution" else ""
            out.append(f"===== {name}{label} =====\n{f.read_text(encoding='utf-8')}")
    return "\n\n".join(out) or f"No '{part}' file for {project_id}."


@server.tool()
def get_progress(course: str = "", last_events: int = 30) -> str:
    """Project statuses and the most recent events (hints used, checks, quiz scores, gaps)."""
    slug = _course(course)
    st = load_state(ROOT, slug)
    return json.dumps({"projects": st["projects"], "events": st.get("events", [])[-int(last_events):]}, indent=1)


@server.tool()
def resume(course: str = "") -> str:
    """Where the learner stopped (project, steps done, last step), the session clock (minutes used of the
    session time in learner.md, break_due), reviews due, and whether learner.md changed after the spec.
    Call it at the start of /deepend:learn and before each new step. A call after a 2-hour pause starts a new session."""
    from .tools import resume_point
    from . import learner
    slug = _course(course)
    r = resume_point(ROOT, slug)
    r["module"] = learner.current(ROOT, slug)   # the module in progress or the next one; None without a module plan
    return json.dumps(r, indent=1)


@server.tool()
def course_overview(course: str = "") -> str:
    """The course overview to show before module 1: modules, projects, capstones, hours, and tools with their
    free path. Empty when the course has no module plan yet (then run `deepend modules <course>`, one model call)."""
    from . import modules as mod
    slug = _course(course)
    return mod.overview(ROOT, slug) or f"No module plan yet. Run: deepend modules {slug} (one model call)."


@server.tool()
def next_module(course: str = "") -> str:
    """The next module that is not done: its lectures, practice mode, mini build, concepts, minutes, and
    whether it ends a project (milestone)."""
    from . import modules as mod
    slug = _course(course)
    m = mod.next_module(ROOT, slug)
    return json.dumps(m, indent=1, ensure_ascii=False) if m else "All modules are done, or there is no module plan yet."


@server.tool()
def start_module(course: str = "", module_id: str = "", stage: str = "read") -> str:
    """Start the next module (or `module_id`), or move it to its next stage: read -> build -> check.
    Returns the mini build, the minutes, the project folder, the reading page, and how much help to give:
    `support` (show, guide, fade, solo) with `how`, plus `adapt` lines from the learner's pace and mastery."""
    from . import learner
    slug = _course(course)
    try:
        return json.dumps(learner.start(ROOT, slug, module_id or None, stage), indent=1, ensure_ascii=False)
    except SystemExit as e:
        return str(e)


@server.tool()
def finish_module(course: str, module_id: str, check: str, explain: str = "", note: str = "") -> str:
    """Close a module after you checked the build. check: pass (right the first time), fixed (right after one
    fix), fail (not right yet: the module stays open). explain: clear, partial, no (the learner's one-sentence
    answer to your "why" question). Returns the next module, the learner model, and `milestone_due` when a
    milestone round is next."""
    from . import learner
    slug = _course(course)
    try:
        return json.dumps(learner.finish(ROOT, slug, module_id, check, explain, note), indent=1, ensure_ascii=False)
    except SystemExit as e:
        return str(e)


@server.tool()
def finish_milestone(course: str, milestone_id: str, quiz_right: int, quiz_total: int, recovered: bool) -> str:
    """Close a milestone after its "break it" round and its quiz. `recovered`: the learner found and fixed the
    fault. With 2 of 3 quiz answers right and a recovery, the projects of the milestone become done."""
    from . import learner
    slug = _course(course)
    try:
        return json.dumps(learner.finish_milestone(ROOT, slug, milestone_id, quiz_right, quiz_total, recovered),
                          indent=1, ensure_ascii=False)
    except SystemExit as e:
        return str(e)


@server.tool()
def learner_model(course: str = "") -> str:
    """The learner model of this course: mastery, pace, engagement, modules done, and hours left."""
    from . import learner
    slug = _course(course)
    try:
        return json.dumps(learner.model(ROOT, slug), indent=1)
    except SystemExit as e:
        return str(e)


@server.tool()
def get_lesson(course: str = "", module_id: str = "", part: str = "") -> str:
    """The reading page of a module. Without `part`: the titles of its parts and the page path (few tokens).
    With `part` (a number or a title): the text of that part only. Use it when the learner asks about a place
    in the lesson. If there is no lesson yet, run `deepend lesson <course> <module>` (one model call)."""
    from . import lessons
    slug = _course(course)
    try:
        r = lessons.outline(ROOT, slug, module_id or None, int(part) if str(part).isdigit() else part)
    except SystemExit as e:
        return str(e)
    if r is None:
        return f"No lesson yet. Run: deepend lesson {slug} {module_id}".strip() + " (one model call, about 1 minute)."
    return json.dumps(r, indent=1, ensure_ascii=False)


@server.tool()
def set_module_status(course: str, module_id: str, status: str) -> str:
    """Set a module status: not_started, in_progress, done, skipped."""
    from . import modules as mod
    if status not in ("not_started", "in_progress", "done", "skipped"):
        return "Unknown status. Use one of: not_started, in_progress, done, skipped"
    slug = _course(course)
    mod.set_module_status(ROOT, slug, module_id, status)
    _log(ROOT, slug, None, f"module:{status}", module_id)
    return f"{module_id} -> {status}"


@server.tool()
def set_project_status(course: str, project_id: str, status: str, note: str = "") -> str:
    """Set a project status: not_started, in_progress, built, quizzed, chaos_passed, done, skipped."""
    if status not in STATUSES:
        return f"Unknown status. Use one of: {', '.join(STATUSES)}"
    slug = _course(course)
    st = load_state(ROOT, slug)
    st["projects"].setdefault(project_id, {})["status"] = status
    if note:
        st["projects"][project_id]["note"] = note
    save_state(ROOT, slug, st)
    _log(ROOT, slug, project_id, f"status:{status}", note)
    return f"{project_id} -> {status}"


@server.tool()
def log_event(course: str, project_id: str, kind: str, detail: str = "") -> str:
    """Record a learning event. kind examples: hint:H1, hint:H2, hint:H3, skip, check:pass, check:fail,
    quiz:4/5, gap:<concept>, chaos:start, chaos:fixed, explain:ok, explain:retry."""
    slug = _course(course)   # first: _course() can switch ROOT to the course folder
    if kind.startswith("step") and project_id:
        st = load_state(ROOT, slug)
        if st["projects"].get(project_id, {}).get("status", "not_started") == "not_started":
            st["projects"].setdefault(project_id, {})["status"] = "in_progress"   # a step means it has started
            save_state(ROOT, slug, st)
    ev = _log(ROOT, slug, project_id, kind, detail)
    return json.dumps(ev)


@server.tool()
def add_gap_project(course: str, from_project: str, title: str, goal: str, concepts: list[str],
                    spec_md: str, solution_md: str, checks: list[dict] | None = None) -> str:
    """Create a small gap project (ID g01, g02...) that targets concepts the learner missed.
    spec_md is learner-facing (no solution). solution_md is tutor-only."""
    slug = _course(course)
    pl = _projects(slug)
    n = 1 + sum(1 for p in pl["projects"] if p["id"].startswith("g"))
    pid = f"g{n:02d}"
    src = next((p for p in pl["projects"] if p["id"] == from_project), {})
    proj = {"id": pid, "title": title, "type": "gap", "origin": "invented", "goal": goal, "concepts": concepts,
            "prereqs": [from_project] if src else [], "lectures": src.get("lectures", []),
            "estimate_minutes": 30, "gap_for": from_project}
    pos = next((i for i, p in enumerate(pl["projects"]) if p["id"] == from_project), len(pl["projects"]) - 1)
    pl["projects"].insert(pos + 1, proj)
    write_json(course_dir(ROOT, slug) / "projects.json", pl)
    pdir = course_dir(ROOT, slug) / "projects" / pid
    write_text(pdir / "spec.md", spec_md.strip() + "\n")
    write_text(pdir / ".solution.md", solution_md.strip() + "\n")
    write_text(pdir / "read.md", "")
    write_json(pdir / "checks.json", checks or [])
    _log(ROOT, slug, pid, "gap:created", f"from {from_project}: {', '.join(concepts)}")
    return json.dumps(proj)


def _course_root(course: str) -> Path:
    """The course folder for tools that work on the folder, not on course data. With a course name, switch to it.
    Without one, use the current folder when it is a course folder."""
    if course:
        _course(course)
    else:
        _refresh()
    return ROOT


@server.tool()
def learner_context(course: str = "") -> str:
    """The learner's own context from learner.md (role, tools, goals). Use it to tailor examples and invented tasks."""
    from .pipeline import load_learner
    from .store import state_dir
    try:
        root = _course_root(course)
    except SystemExit:
        root = ROOT
    text = load_learner(root) or load_learner(state_dir())   # the course copy first, then the shared one
    return text or "learner.md is empty. Ask the learner to fill it in for better invented projects."


@server.tool()
def knowledge_base(course: str = "") -> str:
    """Concepts marked mastered in the knowledge base (kb/*.md with 'status: mastered')."""
    root = _course_root(course)
    return json.dumps({"kb_folder": str(root / "kb"), "mastered": known_concepts(root)}, indent=1)


def main(root: str | None = None) -> None:
    global ROOT, _START
    _START = root
    ROOT = home(root)
    server.run()
