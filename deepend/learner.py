"""The module loop and the learner model. All of it is code: no tokens.

The loop of one module: read (the reading page) -> build (the mini build) -> check -> done.
The learner model reads what happened in the last modules and sets how much help the tutor gives next:

  mastery     from the check result, the explain-back, and the hints of the last 3 modules
  pace        real minutes against planned minutes
  engagement  explain-backs that failed, and a long pause since the last session

Help fades (cognitive apprenticeship: show -> guide -> fade -> solo). The level follows the course progress
first, then mastery moves it one level: a learner who is strong gets less help earlier, a learner who struggles
gets more. The model uses what the learner does. It does not use "learning styles".
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .store import course_dir, load_state, log_event, now, read_json, save_state

STAGES = ("read", "build", "check")
CHECK = {"pass": 1.0, "fixed": 0.6, "fail": 0.0}        # fixed: right after one fix
EXPLAIN = {"clear": 1.0, "partial": 0.5, "no": 0.0}
HINT_SCORE = (1.0, 0.7, 0.4, 0.0)                         # 0, 1, 2, 3 or more hints
RECENT = 3
HIGH, LOW = 0.75, 0.5
FAST, SLOW = 0.8, 1.25
PAUSE_DAYS = 3
LEVELS = ("show", "guide", "fade", "solo")
HOW = {
    "show": ("For the current step only: one worked example in 2 lines or fewer, on a different input than the "
             "learner's (a different node, file, or value: never the learner's own step), with no numbered list. Then the same step for the learner's build is the one action. Later "
             "steps come one at a time. The learner types the key part."),
    "guide": "Give the goal and the first step. Give the next step only when the learner finishes or asks.",
    "fade": "Give the goal only. The learner says the plan in one line, then builds. Check at the end.",
    "solo": "Give the goal only. No steps and no hints, unless the learner asks two times. Check at the end.",
}
T = "%Y-%m-%dT%H:%M:%S"


COMMANDS = {"docker": "docker", "ollama": "ollama", "ngrok": "ngrok", "node": "node", "python": "python3", "git": "git",
            "cloudflared": "cloudflared", "uv": "uv", "ffmpeg": "ffmpeg"}


def installed(setup: list[dict]) -> dict:
    """Which setup tools this computer has already (the MCP server runs on the learner's computer)."""
    import shutil
    out = {}
    for s in setup:
        name = str(s.get("name", ""))
        hits = [cmd for key, cmd in COMMANDS.items() if re.search(r"(?<![a-z])" + key + r"(?![a-z])", name.lower())]
        if hits:
            out[name] = all(shutil.which(c) for c in hits)
    return out


def _plan(root: Path, slug: str) -> dict:
    plan = read_json(course_dir(root, slug) / "modules.json", None)
    if not plan:
        raise SystemExit(f"No module plan for {slug} yet. Run: deepend modules {slug}")
    return plan


def _ts(s: str | None):
    try:
        return dt.datetime.strptime(s or "", T)
    except ValueError:
        return None


def _done(rec: dict) -> bool:
    return rec.get("status") in ("done", "skipped")


def score(rec: dict) -> float | None:
    """0 to 1 for one finished module. None when the module has no check result (skipped, or the setup)."""
    if rec.get("status") != "done" or rec.get("check") not in CHECK:
        return None
    hints = HINT_SCORE[min(int(rec.get("hints") or 0), 3)]
    return round(0.5 * CHECK[rec["check"]] + 0.3 * EXPLAIN.get(rec.get("explain"), 0.5) + 0.2 * hints, 2)


def model(root: Path, slug: str) -> dict:
    """The learner model for this course, from the module records."""
    plan = _plan(root, slug)
    st = load_state(root, slug)
    recs = st.get("modules", {})
    mods = [m for m in plan["modules"] if m["id"] != "m00"]
    done = [m for m in mods if _done(recs.get(m["id"], {}))]
    scored = [(m, recs[m["id"]]) for m in done if score(recs[m["id"]]) is not None]
    recent = scored[-RECENT:]
    out = {"modules_done": len(done), "modules_total": len(mods),
           "mastery": "unknown", "pace": "unknown", "engagement": "ok", "score": None, "pace_ratio": None}
    if recent:
        s = sum(score(r) for _, r in recent) / len(recent)
        out["score"] = round(s, 2)
        out["mastery"] = "high" if s >= HIGH else "low" if s < LOW else "mid"
        timed = [(m, r) for m, r in recent if r.get("minutes")]
        if timed:
            ratio = sum(r["minutes"] for _, r in timed) / max(1, sum(m["minutes"] for m, _ in timed))
            out["pace_ratio"] = round(ratio, 2)
            out["pace"] = "fast" if ratio < FAST else "slow" if ratio > SLOW else "on_plan"
        if sum(1 for _, r in recent if r.get("explain") == "no") >= 2:
            out["engagement"] = "low"
    last = next((_ts(e.get("t")) for e in reversed(st.get("events", []))
                 if _ts(e.get("t")) and e.get("kind") != "session:start"), None)
    if last and (now() - last).days >= PAUSE_DAYS:
        out["engagement"] = "returning"
        out["days_away"] = (now() - last).days
    left = sum(m["minutes"] for m in plan["modules"] if not _done(recs.get(m["id"], {})))
    ratio = min(1.6, max(0.6, out["pace_ratio"] or 1.0))
    out["hours_left"] = round(left * ratio / 60, 1)
    return out


def support(mdl: dict, module: dict) -> str:
    """How much help the tutor gives in this module: show, guide, fade, or solo."""
    total = max(1, mdl["modules_total"])
    frac = mdl["modules_done"] / total
    level = 0 if mdl["modules_done"] < 2 or frac < 0.15 else 1 if frac < 0.6 else 2
    if mdl["modules_done"] >= 2:
        if mdl["mastery"] == "high":
            level += 1
        elif mdl["mastery"] == "low":
            level -= 1
    if module.get("milestone") and mdl["mastery"] != "low" and mdl["modules_done"] >= 2:
        level = max(level, 2)          # the last build of a milestone: the learner plans it
    return LEVELS[min(3, max(0, level))]


def adapt(mdl: dict) -> list[str]:
    """At most 3 short instructions for the tutor, from pace, mastery, and engagement."""
    out = []
    if mdl["engagement"] == "returning":
        out.append(f"The learner was away for {mdl.get('days_away', PAUSE_DAYS)} days. Start with ONE short recall "
                   "question from the last module: one sentence with one question mark, no 'and' that adds a second "
                   "question (2 minutes). No comment on the pause.")
    elif mdl["engagement"] == "low":
        out.append("Start with a 2-minute win: one small step with a result that the learner can see.")
    if mdl["mastery"] == "low":
        out.append("Before the build, the learner says the idea in one sentence. Fix it in one line if it is wrong.")
    if mdl["pace"] == "slow":
        out.append("Cut the build in 2 halves. Offer a stop after the first half.")
    elif mdl["pace"] == "fast" and mdl["mastery"] == "high":
        out.append("After the check, offer one stretch task in one line. It is optional.")
    return out[:3]


def current(root: Path, slug: str) -> dict | None:
    """The module in progress, else the next module. For the resume card."""
    plan = read_json(course_dir(root, slug) / "modules.json", None)
    if not plan:
        return None
    recs = load_state(root, slug).get("modules", {})
    for m in plan["modules"]:
        r = recs.get(m["id"], {})
        if not _done(r):
            return {"id": m["id"], "title": m["title"], "status": r.get("status", "not_started"),
                    "stage": r.get("stage"), "minutes": m["minutes"]}
    return None


def start(root: Path, slug: str, module_id: str | None = None, stage: str = "read") -> dict:
    """Start a module, or move it to its next stage (read -> build -> check). Returns what the tutor needs."""
    from . import lessons
    from .tools import build_dir
    if stage not in STAGES:
        raise SystemExit(f"Unknown stage. Use one of: {', '.join(STAGES)}")
    plan = _plan(root, slug)
    st = load_state(root, slug)
    recs = st.setdefault("modules", {})
    m = (next((x for x in plan["modules"] if x["id"] == module_id), None) if module_id
         else next((x for x in plan["modules"] if not _done(recs.get(x["id"], {}))), None))
    if not m:
        raise SystemExit("All modules are done." if not module_id else f"No module {module_id}. Run: deepend overview {slug}")
    course_start = not any(r.get("started") or _done(r) for r in recs.values())   # nothing started yet
    rec = recs.setdefault(m["id"], {})
    first = not rec.get("started")
    t = now().strftime(T)
    rec.update({"status": "in_progress", "stage": stage})
    rec.setdefault("started", t)
    if stage != "read":
        rec.setdefault("read_done", t)
    pid = m.get("project")
    if pid and st["projects"].setdefault(pid, {}).get("status", "not_started") == "not_started":
        st["projects"][pid]["status"] = "in_progress"
    save_state(root, slug, st)
    if first:
        log_event(root, slug, pid, "module:start", m["id"])
    folder = ""
    if pid:
        bd = build_dir(root, slug, pid)
        bd.mkdir(parents=True, exist_ok=True)
        folder = str(bd)
    mdl = model(root, slug)
    level = support(mdl, m)
    page = lessons.page_dir(root, slug) / f"{m['id']}.html"
    has_lesson = (lessons.lesson_dir(root, slug) / f"{m['id']}.md").exists()
    out = {"id": m["id"], "title": m["title"], "stage": stage, "mode": m.get("mode"), "minutes": m["minutes"],
           "mini_build": m["mini_build"], "concepts": m.get("concepts", []), "lectures": m.get("lectures", []),
           "milestone": bool(m.get("milestone")), "folder": folder,
           "support": level, "how": HOW[level], "adapt": adapt(mdl),
           "lesson": {"ready": has_lesson, "page": str(page) if has_lesson else "",
                      "command": "" if has_lesson else f"deepend lesson {slug} {m['id']}"}}
    if m.get("setup"):
        out["setup"] = m["setup"]
        out["installed"] = installed(m["setup"])
    elif mdl["modules_done"] == 0 and stage == "read" and m["id"] != "m00":
        # the first module of the course: one short try before the page (a pretest helps the reading)
        out["first_try"] = ("Before the page: one guess of 3 minutes or fewer about the idea of this module (what "
                            "this module builds and how it works), applied to the learner's own tools or data from "
                            "learner_context. Not a general question about their job, and no definitions. In this reply, give only that one try, and wait for the learner's "
                            "answer: no reading page, no explanation, and no build yet. After the answer, give one "
                            "line of feedback, then hand over the page.")
    if course_start:   # the tool hands over the overview, so the tutor cannot skip it
        from . import modules as mod
        out = {"show_first": mod.overview(root, slug),
               "show_first_how": "This is the first module of the course. Show `show_first` to the learner as it "
                                 "is, before anything else. Then ask: \"Start now?\" Wait for the answer.", **out}
    return out


def _minutes(events: list[dict], rec: dict, planned: int, end: dt.datetime) -> int:
    """Real minutes of a module: the step minutes that the tutor logged, else the wall clock (with a cap)."""
    a = _ts(rec.get("started"))
    if not a:
        return planned
    steps = 0
    for e in events:
        t = _ts(e.get("t"))
        if t and a <= t <= end and str(e.get("kind", "")).startswith("step"):
            mm = re.search(r"\((\d+)\s*min", e.get("detail", ""))
            steps += int(mm.group(1)) if mm else 5
    wall = (end - a).total_seconds() / 60
    return int(round(steps if steps else min(wall, planned * 3))) or 1


def finish(root: Path, slug: str, module_id: str, check: str, explain: str = "", note: str = "") -> dict:
    """Close a module after its check. check: pass, fixed, fail. explain: clear, partial, no."""
    if check not in CHECK:
        raise SystemExit("check must be one of: pass, fixed, fail")
    if explain and explain not in EXPLAIN:
        raise SystemExit("explain must be one of: clear, partial, no")
    plan = _plan(root, slug)
    m = next((x for x in plan["modules"] if x["id"] == module_id), None)
    if not m:
        raise SystemExit(f"No module {module_id}. Run: deepend overview {slug}")
    st = load_state(root, slug)
    rec = st.setdefault("modules", {}).setdefault(module_id, {})
    end = now()
    events = st.get("events", [])
    a = _ts(rec.get("started")) or end
    pid = m.get("project")
    rec["hints"] = sum(1 for e in events if e.get("project") == pid and _ts(e.get("t")) and a <= _ts(e["t"]) <= end
                       and (str(e.get("kind", "")).startswith("hint") or e.get("kind") == "skip"))
    rec["check"] = check
    if explain:
        rec["explain"] = explain
    if note:
        rec["note"] = note
    if check == "fail":
        rec.update({"status": "in_progress", "stage": "build"})
        rec["tries"] = int(rec.get("tries") or 0) + 1
        save_state(root, slug, st)
        log_event(root, slug, pid, "module:retry", module_id)
        return {"done": False, "id": module_id, "tries": rec["tries"],
                "do": ("Give one smaller step toward the same build. " if rec["tries"] < 2 else
                       "Show the fix for this part, then the learner does the next part alone. ")
                      + "Neutral tone: cause, then fix."}
    rec.update({"status": "done", "stage": None, "finished": end.strftime(T),
                "minutes": _minutes(events, rec, m["minutes"], end), "planned": m["minutes"]})
    rec["score"] = score(rec)
    built = []
    if pid and all(_done(st["modules"].get(x["id"], {})) for x in plan["modules"] if x.get("project") == pid):
        if st["projects"].setdefault(pid, {}).get("status") in (None, "not_started", "in_progress"):
            st["projects"][pid]["status"] = "built"
            built.append(pid)
    save_state(root, slug, st)
    log_event(root, slug, pid, "module:done", f"{module_id} check={check} explain={explain or '-'} "
                                              f"hints={rec['hints']} ({rec['minutes']} min)")
    try:   # the outline on the reading pages shows the new progress
        from . import lessons
        lessons.refresh(root, slug)
    except Exception:
        pass
    mdl = model(root, slug)
    nxt = current(root, slug)
    out = {"done": True, "id": module_id, "minutes": rec["minutes"], "planned": m["minutes"], "hints": rec["hints"],
           "learner": {k: mdl[k] for k in ("mastery", "pace", "engagement", "modules_done", "modules_total", "hours_left")},
           "next": nxt, "course_complete": nxt is None}
    if built:
        out["projects_built"] = built
    try:
        from .tools import notion_ids
        if notion_ids(root).get("root"):   # the learner uses Notion: the lesson and notes go there now
            out["notion_sync"] = {"lesson": module_id, "title": m["title"],
                                  "do": "Sync to Notion now, in this reply: follow /deepend:sync for this course. "
                                        "It pushes only pages that changed, with this lesson. Then one line: "
                                        "\"Saved to Notion: <lesson title>.\""}
    except Exception:
        pass
    if m.get("milestone"):
        arc = next((a for a in plan.get("milestones", []) if a["id"] == m.get("arc")), None)
        if arc:
            concepts = []
            for x in plan["modules"]:
                if x.get("arc") == arc["id"]:
                    concepts += [c for c in x.get("concepts", []) if c not in concepts]
            out["milestone_due"] = {"id": arc["id"], "title": arc["title"], "concepts": concepts[:12],
                                    "do": "Run the milestone round now: 'break it' on this build, then 3 quiz "
                                          "questions on these concepts. Then call finish_milestone."}
    return out


def finish_milestone(root: Path, slug: str, milestone_id: str, quiz_right: int, quiz_total: int,
                     recovered: bool) -> dict:
    """Close a milestone after its 'break it' round and its quiz. Its projects become done."""
    plan = _plan(root, slug)
    arc = next((a for a in plan.get("milestones", []) if a["id"] == milestone_id), None)
    if not arc:
        raise SystemExit(f"No milestone {milestone_id}.")
    st = load_state(root, slug)
    ok = recovered and quiz_total > 0 and quiz_right / quiz_total >= 2 / 3
    st.setdefault("milestones", {})[milestone_id] = {
        "quiz": f"{quiz_right}/{quiz_total}", "recovered": bool(recovered), "passed": ok,
        "t": now().strftime(T)}
    done = []
    if ok:
        for pid in arc.get("projects", []):
            mods = [x for x in plan["modules"] if x.get("project") == pid and x["id"] != "m00"]
            if mods and all(_done(st.get("modules", {}).get(x["id"], {})) for x in mods):
                st["projects"].setdefault(pid, {})["status"] = "done"
                done.append(pid)
    save_state(root, slug, st)
    log_event(root, slug, None, "milestone:" + ("passed" if ok else "open"),
              f"{milestone_id} quiz={quiz_right}/{quiz_total} recovered={recovered}")
    return {"milestone": milestone_id, "title": arc["title"], "passed": ok, "projects_done": done,
            "do": "Celebrate in one short line. Then go on with the next module." if ok else
                  "Make one gap project for the weakest concept (add_gap_project), then go on. No blame."}


def report(root: Path, slug: str) -> str:
    """The learner model in plain words (deepend learner <course>)."""
    mdl = model(root, slug)
    nxt = current(root, slug)
    lines = [f"Modules done: {mdl['modules_done']} of {mdl['modules_total']}. About {mdl['hours_left']} hours left.",
             f"Mastery: {mdl['mastery']}" + (f" (score {mdl['score']})" if mdl["score"] is not None else "") + ".",
             f"Pace: {mdl['pace'].replace('_', ' ')}" + (f" (real time ÷ plan = {mdl['pace_ratio']})" if mdl["pace_ratio"] else "") + ".",
             f"Engagement: {mdl['engagement']}."]
    if nxt:
        plan = _plan(root, slug)
        m = next(x for x in plan["modules"] if x["id"] == nxt["id"])
        lines.append(f"Next: {nxt['title']} ({nxt['minutes']} minutes). Help level: {support(mdl, m)}.")
    return "\n".join(lines)
