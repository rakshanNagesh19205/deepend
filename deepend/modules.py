"""The module plan: the course in its own order, cut into modules of about 30 to 60 minutes of learner time.
Each module has a practice mode and a mini build that adds to a project; the projects are the milestones.

The grouping is code (no tokens). One model call adds the parts that need judgment: the practice mode and the
mini build of each module, the tools with a free path, a short course overview, and the learner's own capstone.
"""
from __future__ import annotations

import re

import json
import time
from pathlib import Path

from . import prompts
from .store import course_dir, iter_lectures, load_state, read_json, save_state, write_json

MODES = ("code_build", "tool_build", "craft", "scenario", "concept")
MIN_VIDEO = 12          # a section shorter than this joins the next one (same project)
MAX_VIDEO = 45          # a module never holds more video than this; a longer section is split
# Time budget. In a build course the instructor builds on screen for much of the video, so the learner's own
# build replaces that watching; it is not extra time. The whole plan aims at half of the course's listed time,
# and never more than 75% of the video time.
VIDEO_SHARE = 0.75
LISTED_SHARE = 0.5
MODULE_MIN, MODULE_MAX = 15, 50
SETUP_MIN, SETUP_MAX, SETUP_EACH = 20, 45, 15   # the setup module: 15 minutes for each tool to set up
SIZE_WEIGHT = {"small": 0.7, "medium": 1.0, "large": 1.4}   # the build size moves minutes between modules
SIZE_FLOOR = {"small": 15, "medium": 20, "large": 25}       # a large build never gets the shortest slot
EXTRA_MAX = 20          # first-time account or sign-in setup inside a module, in minutes
SOFT_TYPES = ("scenario", "gap")   # projects without a working build; a milestone does not end on one
ARC_MIN_VIDEO = 120     # a milestone covers at least about 2 hours of video: small projects in a row join
ARC_LAST_MIN = 60       # a last group shorter than this joins the milestone before it
DEFAULT_MODE = {"build": "code_build", "analysis": "tool_build", "scenario": "scenario", "capstone": "code_build",
                "gap": "concept"}


def lecture_minutes(lec: dict, digest: dict | None = None) -> float:
    """Video minutes, or reading minutes for a text lecture (150 words a minute), or 5."""
    if lec.get("duration"):
        return round(float(lec["duration"]) / 60, 1)
    words = sum(len(str(s.get("text", "")).split()) for s in lec.get("segments", []) or [])
    if words:
        return round(max(1.0, words / 150), 1)
    return 5.0


def group(course: dict, projects: list[dict]) -> list[dict]:
    """Cut the lectures into modules, in course order, without crossing a project boundary."""
    proj_of = {lid: p["id"] for p in projects for lid in p.get("lectures", [])}
    modules: list[dict] = []
    cur = None
    for ch, lec in iter_lectures(course):
        pid = proj_of.get(lec["id"])
        mins = lecture_minutes(lec)
        new = (cur is None or cur["project"] != pid
               or cur["video_minutes"] + mins > MAX_VIDEO and cur["video_minutes"] > 0
               or ch["title"] != cur["chapter"] and cur["video_minutes"] >= MIN_VIDEO)
        if new:
            cur = {"project": pid, "chapter": ch["title"], "lectures": [], "video_minutes": 0.0}
            modules.append(cur)
        cur["lectures"].append(lec["id"])
        cur["video_minutes"] = round(cur["video_minutes"] + mins, 1)
    # a very short last piece of a project joins the module before it
    merged: list[dict] = []
    for m in modules:
        if merged and m["video_minutes"] < 5 and merged[-1]["project"] == m["project"]:
            merged[-1]["lectures"] += m["lectures"]
            merged[-1]["video_minutes"] = round(merged[-1]["video_minutes"] + m["video_minutes"], 1)
        else:
            merged.append(m)
    parts: dict[str, int] = {}
    for i, m in enumerate(merged, 1):
        m["id"] = f"m{i:02d}"
        parts[m["chapter"]] = parts.get(m["chapter"], 0) + 1
        m["part"] = parts[m["chapter"]]
    for m in merged:
        total = parts[m["chapter"]]
        m["title"] = m["chapter"] if total == 1 else f"{m['chapter']} (part {m['part']} of {total})"
        del m["part"]
    make_arcs(merged, soft_projects(projects))
    mark_milestones(merged)
    return merged


def soft_projects(projects: list[dict]) -> set:
    """Projects with no working build (a design exercise, a review). Empty when most of the course is like
    that (a people-skills course), because then every milestone ends on one."""
    soft = {p["id"] for p in projects if p.get("type") in SOFT_TYPES}
    return soft if len(soft) * 2 < len(projects) else set()


def mark_milestones(modules: list[dict]) -> None:
    """The milestone of an arc is its last module with something to break (not a concept module)."""
    last: dict[str, dict] = {}
    for m in modules:
        m["milestone"] = False
        if m.get("id") != "m00" and (m.get("mode") != "concept" or m["arc"] not in last):
            last[m["arc"]] = m
    for m in last.values():
        m["milestone"] = True


def make_arcs(modules: list[dict], soft: set | None = None) -> list[dict]:
    """Join small projects that follow each other into milestone groups ("arcs") of about 2 hours of video or
    more. Each module gets an "arc" id. A project is never split between two arcs. An arc does not end on a
    "soft" project (no working build): that project opens the next arc."""
    order, video = [], {}
    for m in modules:
        if m["project"] not in video:
            order.append(m["project"])
            video[m["project"]] = 0.0
        video[m["project"]] += m["video_minutes"]
    arcs, cur = [], None
    for pid in order:
        if cur is None or cur["video_minutes"] >= ARC_MIN_VIDEO:
            cur = {"projects": [], "video_minutes": 0.0}
            arcs.append(cur)
        cur["projects"].append(pid)
        cur["video_minutes"] += video[pid]
    if len(arcs) > 1 and arcs[-1]["video_minutes"] < ARC_LAST_MIN:
        arcs[-2]["projects"] += arcs[-1]["projects"]
        arcs[-2]["video_minutes"] += arcs.pop()["video_minutes"]
    for a, nxt in zip(arcs, arcs[1:]):
        while len(a["projects"]) > 1 and a["projects"][-1] in (soft or ()):
            pid = a["projects"].pop()
            nxt["projects"].insert(0, pid)
            a["video_minutes"] -= video[pid]
            nxt["video_minutes"] += video[pid]
    arc_of = {}
    for i, a in enumerate(arcs, 1):
        a["id"] = f"a{i}"
        a["video_minutes"] = round(a["video_minutes"], 1)
        for pid in a["projects"]:
            arc_of[pid] = a["id"]
    for m in modules:
        m["arc"] = arc_of[m["project"]]
    return arcs


GENERIC = {"self", "hosted", "self-hosted", "with", "free", "plan", "local", "model", "models", "small", "community",
           "edition", "quick", "tunnel", "desktop", "and", "the", "for", "your", "tool", "tools", "setup", "account"}


def used(name: str, modules: list[dict]) -> bool:
    """A setup tool stays only when a mini build names it (for example 'Ollama' or 'ngrok'). The model can add a
    setup that no build needs (a prompting course got a local model)."""
    words = {w for w in re.findall(r"[a-z0-9][a-z0-9.+-]{2,}", name.lower()) if w not in GENERIC}
    text = " ".join(m.get("mini_build", "") for m in modules).lower()
    return any(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", text) for w in words)


def budget(modules: list[dict], listed_hours: float | None = None) -> float:
    """Minutes for each module from the time goal. Returns the ratio of plan time to video time.
    A module's "size" (small, medium, large) moves minutes between modules; the total stays the same.
    "setup_minutes" (a first-time account or sign-in) is added to its module and taken from the total."""
    video = sum(m["video_minutes"] for m in modules) or 1.0
    target = video * VIDEO_SHARE
    if listed_hours:
        target = min(target, listed_hours * 60 * LISTED_SHARE)
    weight = lambda m: m["video_minutes"] * SIZE_WEIGHT.get(m.get("size"), 1.0)
    extra = lambda m: min(EXTRA_MAX, max(0, int(m.get("setup_minutes") or 0)))
    per = max(0.0, target - sum(extra(m) for m in modules)) / (sum(weight(m) for m in modules) or 1.0)
    for m in modules:
        floor = SIZE_FLOOR.get(m.get("size"), MODULE_MIN)
        m["minutes"] = int(min(MODULE_MAX, max(floor, round(weight(m) * per + extra(m)))))
    return target / video


def _outline(course: dict, modules: list[dict], digests: dict) -> str:
    titles = {lec["id"]: lec["title"] for _, lec in iter_lectures(course)}
    lines = []
    for m in modules:
        concepts, builds = [], []
        for lid in m["lectures"]:
            d = digests.get(lid, {})
            concepts += [c["name"] for c in d.get("concepts", [])[:4]]
            if d.get("builds"):
                builds.append(str(d["builds"])[:120].replace("\n", " "))
        lec_titles = "; ".join(titles.get(l, l) for l in m["lectures"])[:240]
        lines.append(f"- {m['id']} [{m['project'] or '-'}, {m['arc']}] {m['title']} ({round(m['video_minutes'])}m video, "
                     f"about {m['minutes']} min) :: "
                     f"{lec_titles} :: builds: {' | '.join(builds)[:240] or '-'} :: "
                     f"concepts: {', '.join(dict.fromkeys(concepts))[:200] or '-'}")
    return "\n".join(lines)


CAPSTONE_WORDS = ("capstone", "final project")


from .pipeline import source_note  # noqa: E402


def build(root: Path, slug: str, force: bool = False, backend=None, listed_hours: float | None = None) -> dict:
    """Write modules.json for a planned course (one model call). Needs projects.json (the plan step)."""
    from .llm import extract_json, make_backend
    from .pipeline import load_digests, load_learner, run_config
    path = course_dir(root, slug) / "modules.json"
    if path.exists() and not force:
        return read_json(path)
    course = read_json(course_dir(root, slug) / "course.json")
    plan = read_json(course_dir(root, slug) / "projects.json", None)
    if not plan or not plan.get("projects"):
        raise SystemExit(f"No project plan for {slug} yet. Run: deepend prepare {slug}")
    projects = [p for p in plan["projects"] if p.get("type") != "capstone"]
    if path.exists() and listed_hours is None:
        listed_hours = (read_json(path, {}) or {}).get("listed_hours")
    modules = group(course, projects)
    arcs = make_arcs(modules, soft_projects(projects))
    budget(modules, listed_hours)
    digests = load_digests(root, slug)
    backend = backend or make_backend(run_config(root, slug), root, "prepare")
    titles = {p["id"]: p["title"] for p in projects}
    proj_lines = "\n".join(f"- {p['id']} {p['title']} ({p.get('type', 'build')}): {p.get('goal', '')}" for p in projects)
    arc_lines = "\n".join(f"- {a['id']}: projects {', '.join(titles.get(x, x) for x in a['projects'])}" for a in arcs)
    raw = backend.complete(prompts.MODULES.format(
        course_title=course["title"], source=source_note(course), learner=load_learner(root) or "(empty)",
        projects=proj_lines, arcs=arc_lines, modules=_outline(course, modules, digests)), tier="smart")
    data = extract_json(raw) or {}
    by_id = {m.get("id"): m for m in data.get("modules") or [] if isinstance(m, dict)}
    ptype = {p["id"]: p.get("type", "build") for p in projects}
    for m in modules:
        got = by_id.get(m["id"], {})
        mode = got.get("mode") if got.get("mode") in MODES else DEFAULT_MODE.get(ptype.get(m["project"]), "code_build")
        m["mode"] = mode
        m["title"] = str(got.get("title") or m["title"])[:80]
        m["mini_build"] = str(got.get("mini_build") or "One small build that uses this module's idea.")
        m["concepts"] = [str(c) for c in (got.get("concepts") or [])][:4]
        m["size"] = got.get("size") if got.get("size") in SIZE_WEIGHT else "medium"
        try:
            m["setup_minutes"] = min(EXTRA_MAX, max(0, int(got.get("setup_minutes") or 0)))
        except (TypeError, ValueError):
            m["setup_minutes"] = 0
    budget(modules, listed_hours)      # again, now with the build sizes
    mark_milestones(modules)           # again, now with the modes
    setup = [s for s in data.get("setup") or [] if isinstance(s, dict) and s.get("name") and used(s["name"], modules)]
    if setup:   # free paths that need setup come first, so module 1 already runs on them
        names = ", ".join(str(s["name"]) for s in setup)
        modules.insert(0, {"id": "m00", "project": modules[0]["project"] if modules else None,
                           "arc": modules[0]["arc"] if modules else "a1", "chapter": "Setup",
                           "title": "Set up your free tools", "lectures": [], "video_minutes": 0.0,
                           "minutes": min(SETUP_MAX, max(SETUP_MIN, SETUP_EACH * len(setup))), "milestone": False, "mode": "tool_build",
                           "mini_build": f"Install and start {names}, then run one tiny test in each.",
                           "concepts": [], "setup": setup})
    video = sum(m["video_minutes"] for m in modules)
    planned = sum(m["minutes"] for m in modules)
    cap = data.get("own_capstone") if isinstance(data.get("own_capstone"), dict) else {}
    tools = [t for t in data.get("tools") or [] if isinstance(t, dict) and t.get("name")]
    arc_titles = {a.get("id"): str(a.get("title") or "") for a in data.get("arcs") or [] if isinstance(a, dict)}
    course_cap = next(({"title": p["title"], "goal": p.get("goal", "")} for p in reversed(projects)
                       if any(w in p["title"].lower() for w in CAPSTONE_WORDS)), None)
    invented_cap = next(({"title": p["title"], "goal": p.get("goal", "")} for p in plan["projects"]
                         if p.get("type") == "capstone"), None)
    own = invented_cap or {"title": str(cap.get("title") or "Your own capstone"),
                           "goal": str(cap.get("goal") or "A larger build of your own design, made without hints.")}
    out = {
        "version": 1, "course": slug, "title": course["title"],
        "overview": str(data.get("overview") or "").strip(),
        "video_hours": round(video / 60, 1), "plan_hours": round(planned / 60, 1), "listed_hours": listed_hours,
        "milestones": [{"id": a["id"], "title": arc_titles.get(a["id"]) or " + ".join(titles.get(x, x) for x in a["projects"]),
                        "projects": a["projects"], "modules": [m["id"] for m in modules if m.get("arc") == a["id"] and m["id"] != "m00"]}
                       for a in arcs],
        "projects": [{"id": p["id"], "title": p["title"], "goal": p.get("goal", ""),
                      "modules": [m["id"] for m in modules if m["project"] == p["id"] and m["id"] != "m00"]} for p in projects],
        "course_capstone": course_cap,
        "own_capstone": own if not course_cap or own["title"] != course_cap["title"] else
        {"title": "Your own capstone", "goal": "A larger build of your own design, made without hints."},
        "tools": [{"name": str(t["name"]), "used_for": str(t.get("used_for", "")),
                   "cost": t.get("cost") if t.get("cost") in ("free", "free_tier", "paid", "plan") else "free",
                   "free_path": str(t.get("free_path", "")), "window": str(t.get("window", ""))} for t in tools],
        "modules": modules,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    write_json(path, out)
    return out


def module_status(root: Path, slug: str) -> dict:
    return load_state(root, slug).get("modules", {})


def set_module_status(root: Path, slug: str, mid: str, status: str) -> None:
    st = load_state(root, slug)
    st.setdefault("modules", {}).setdefault(mid, {})["status"] = status
    save_state(root, slug, st)


def next_module(root: Path, slug: str) -> dict | None:
    data = read_json(course_dir(root, slug) / "modules.json", None)
    if not data:
        return None
    done = module_status(root, slug)
    for m in data["modules"]:
        s = done.get(m["id"], {}).get("status", "not_started")
        if s not in ("done", "skipped"):
            return {**m, "status": s}
    return None


COST_WORD = {"free": "free", "free_tier": "free tier", "paid": "paid", "plan": "covered by your Claude plan"}


def _n(k: int, word: str) -> str:
    return f"{k} {word}" if k == 1 else f"{k} {word}s"


def overview(root: Path, slug: str) -> str:
    """The course overview that the learner sees before module 1. Plain Markdown, no tokens."""
    data = read_json(course_dir(root, slug) / "modules.json", None)
    if not data:
        return ""
    done = module_status(root, slug)
    n_done = sum(1 for m in data["modules"] if done.get(m["id"], {}).get("status") in ("done", "skipped"))
    lines = [f"# {data['title']}", ""]
    if data.get("overview"):
        lines += [data["overview"], ""]
    listed = f" The course page lists {data['listed_hours']} hours." if data.get("listed_hours") else ""
    lines += [f"**Your plan:** {_n(len(data['modules']), 'module')} in the course order, about "
              f"{data['plan_hours']} hours."
              + (f" The course has {data['video_hours']} hours of video." if data["video_hours"] else "") + listed,
              f"**Done:** {n_done} of {len(data['modules'])} modules.", "",
              "**What you build (each milestone ends with a \"break it\" round):**"]
    if data["modules"] and data["modules"][0]["id"] == "m00":
        lines.append(f"- First: set up your free tools (about {data['modules'][0]['minutes']} minutes)")
    for a in data.get("milestones") or []:
        lines.append(f"- {a['title']} ({_n(len(a['modules']), 'module')})")
    if data.get("course_capstone"):
        lines.append(f"- Course capstone: {data['course_capstone']['title']}")
    if data.get("own_capstone"):
        lines.append(f"- Your own capstone, without hints: {data['own_capstone']['title']}")
    if data.get("tools"):
        lines += ["", "**Tools (free paths only):**"]
        for t in data["tools"]:
            path = f" — {t['free_path']}" if t.get("free_path") else ""
            lines.append(f"- {t['name']} ({COST_WORD.get(t['cost'], t['cost'])}){path}")
    return "\n".join(lines) + "\n"


def plan_json(root: Path, slug: str) -> str:
    data = read_json(course_dir(root, slug) / "modules.json", None)
    return json.dumps(data, indent=1, ensure_ascii=False) if data else ""
