"""Run the deepend user test: synthetic learners use the real plugin, and a judge scores each session.

    python -m usertest.run --course ~/deepend/ai-prompting-for-everyone --persona maya
    python -m usertest.run --course <folder> --persona all --parallel 2
    python -m usertest.run --probe --course <folder>      # one cheap call: is the plugin visible?
    python -m usertest.run --list                          # personas and journeys

Every run uses model calls through your own `claude` login. The budget stops a run when it is reached.
Results go to ~/.deepend-usertest/runs/<time>/ (outside the repository: transcripts hold course content).
"""
import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("SCENARIO_DISABLE_SIMULATION_REPORT_INFO", "1")
os.environ.pop("LANGWATCH_API_KEY", None)   # nothing leaves this computer

import logging  # noqa: E402

import scenario  # noqa: E402

logging.getLogger("scenario._events.event_reporter").setLevel(logging.ERROR)   # the "no LangWatch key" line

from . import personas as P  # noqa: E402
from . import rubric, sandbox  # noqa: E402
from .agents import ISOLATION, Judge, LearnerAgent, Session, TutorAgent, tutor_env, tutor_flags  # noqa: E402
from .claude import Ledger, ask  # noqa: E402

REPO = Path(__file__).resolve().parents[1]

JOURNEYS = {
    "first_session": {"id": "first_session", "start": "anywhere", "windows": 1,
                      "desc": "Opens a new Claude Code window in an unrelated folder and works one session."},
    "next_day": {"id": "next_day", "start": "anywhere", "windows": 2,
                 "desc": "One session, then a new window on the next day: does the tutor continue at the right step?"},
    "in_course_folder": {"id": "in_course_folder", "start": "course", "windows": 1,
                         "desc": "Opens Claude Code inside the course folder and works one session."},
}

NEXT_DAY = ("It is the next day. You open a NEW Claude Code window. The tutor does not remember yesterday's chat. "
            "Type what your character would type to continue.")


def resolve_course(arg):
    if not arg:
        arg = os.environ.get("USERTEST_COURSE")
    if not arg:
        raise SystemExit("Give a prepared course: --course <folder or name in your library>.")
    p = Path(arg).expanduser()
    if not p.exists():
        lib = Path(os.environ.get("DEEPEND_LIBRARY", Path.home() / "deepend")).expanduser()
        p = next((c for c in (lib / arg, lib / "courses" / arg) if c.exists()), lib / arg)
    if not p.exists():
        raise SystemExit(f"Course not found: {arg}")
    return p.resolve()


async def run_one(persona, journey, course, out_base, args, printer, rep=1):
    run_id = f"{persona.id}-{journey['id']}" + (f"-r{rep}" if args.repeat > 1 else "")
    out_dir = out_base / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    sb = sandbox.make(out_base / "sandboxes", course, persona, run_id, bin_first=REPO / "bin")
    s = Session(persona, journey, sb, Ledger(args.budget * journey["windows"]), out_dir,
                args.turns * journey["windows"], printer)
    tutor = TutorAgent(s, tutor_flags(REPO, sb, args.tutor_model, args.effort, args.isolation),
                       tutor_env(sb, args.isolation))
    learner = LearnerAgent(s, args.learner_model)
    judge = Judge(s, args.judge_model, learner)

    async def after_turn(state):
        last = next((e for e in reversed(s.log) if e["role"] == "learner"), {})
        overtime = s.minutes >= persona.session_minutes * 1.5
        if s.stop_reason:
            return await judge.verdict()
        if last.get("stop") or overtime:
            if s.window < journey["windows"]:
                s.window += 1
                s.minutes = 0.0
                tutor.new_window(day=s.window - 1)
                learner.pending = NEXT_DAY
                s.add(role="harness", text=f"window {s.window} opens (next day)")
                printer(f"{persona.id}: window {s.window} opens (next day).")
                return None
            s.stop_reason = last.get("stop") or "over the session time"
            return await judge.verdict()
        return None

    script = []
    for _ in range(s.max_turns):
        script += [scenario.user(), scenario.agent(), after_turn]
    script.append(scenario.judge())
    printer(f"{persona.id}: start ({journey['id']}{f', run {rep}' if args.repeat > 1 else ''}, up to {s.max_turns} turns, "
            f"budget ${s.ledger.budget:.2f}).")
    t0 = time.time()
    try:
        await scenario.run(name=f"deepend {run_id}", description=f"{persona.summary}. {journey['desc']}",
                           agents=[tutor, learner, judge], script=script, verbose=False)
    except Exception as e:  # a crash in one persona must not stop the others
        s.add(role="harness", text=f"run error: {type(e).__name__}: {e}")
        if not (out_dir / "verdict.json").exists():
            s.stop_reason = s.stop_reason or f"run error: {e}"
            await judge.verdict()
    v = json.loads((out_dir / "verdict.json").read_text()) if (out_dir / "verdict.json").exists() else {
        "persona": persona.id, "journey": journey["id"], "summary": "no verdict", "passed": [], "failed": [],
        "inconclusive": rubric.CRITERIA_IDS, "metrics": rubric.metrics(s.log), "problems": []}
    v["minutes_wall"] = round((time.time() - t0) / 60, 1)
    v["repeat"] = rep
    (out_dir / "verdict.json").write_text(json.dumps(v, indent=2, ensure_ascii=False))
    printer(f"{persona.id}: done. Passed {len(v['passed'])}, failed {len(v['failed'])}. "
            f"Spent ${s.ledger.spent:.2f}. Transcript: {out_dir / 'transcript.md'}")
    return v


def previous_run(runs_dir, current):
    older = sorted(p for p in runs_dir.iterdir() if p.is_dir() and not p.is_symlink() and p != current
                   and (p / "summary.json").exists())
    return older[-1] if older else None


def _rate(vs):
    passed = sum(len(v["passed"]) for v in vs)
    judged = sum(len(v["passed"]) + len(v["failed"]) for v in vs)
    return passed, judged, (round(100 * passed / judged) if judged else 0)


def _mastery(vs):
    """'3 alone, 1 one slip, 1 not able (of 5)' over the runs that reached a mastery task."""
    scores = [(v.get("mastery") or {}).get("score") for v in vs]
    done = [x for x in scores if x]
    if not done:
        return "not measured"
    return (f"{done.count('alone_correct')} alone, {done.count('one_slip')} one slip, "
            f"{done.count('not_able')} not able (of {len(done)})")


def write_report(out_base, verdicts, prev_dir):
    prev = json.loads((prev_dir / "summary.json").read_text()) if prev_dir else []
    p_all, j_all, r_all = _rate(verdicts)
    head = f"Run: {out_base.name}. Mastery: {_mastery(verdicts)}. Checks passed: {p_all} of {j_all} judged ({r_all}%)."
    if prev:
        pp, pj, pr = _rate(prev)
        head += f" Previous run {prev_dir.resolve().name}: mastery {_mastery(prev)}; checks {pp} of {pj} ({pr}%)."
    lines = ["# deepend user test", "", head, "",
             "| Learner | Run | Mastery | Passed | Failed | Confusion avg | Motivation avg | Replies ≤150 words | Learner min | Cost | Stop |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for v in verdicts:
        m = v.get("metrics", {})
        share = m.get("tutor_share_150")
        lines.append(f"| {v['persona']} ({v['journey']}) | {v.get('repeat', 1)} | {(v.get('mastery') or {}).get('score') or '-'} | "
                     f"{len(v['passed'])}/{len(rubric.CRITERIA_IDS)} | "
                     f"{', '.join(v['failed']) or '-'} | {m.get('confusion_avg')} | {m.get('motivation_avg')} | "
                     f"{f'{round(share * 100)}%' if share is not None else '-'} | {m.get('learner_minutes')} | "
                     f"${m.get('cost_usd_total', 0):.2f} | "
                     f"{(v.get('stop_reason') or '-')[:60]} |")
    lines += ["", "## Checks across all runs", "",
              "| Check | Pass | Fail | Not reached | Pass rate | Previous run |", "|---|---|---|---|---|---|"]
    for cid in rubric.CRITERIA_IDS:
        ps, fl = sum(cid in v["passed"] for v in verdicts), sum(cid in v["failed"] for v in verdicts)
        pps, pfl = sum(cid in v["passed"] for v in prev), sum(cid in v["failed"] for v in prev)
        rate = f"{round(100 * ps / (ps + fl))}%" if ps + fl else "-"
        prate = f"{round(100 * pps / (pps + pfl))}%" if pps + pfl else "-"
        lines.append(f"| {cid} | {ps} | {fl} | {sum(cid in v['inconclusive'] for v in verdicts)} | {rate} | {prate} |")
    for v in verdicts:
        lines += ["", f"## {v['persona']} ({v['journey']}, run {v.get('repeat', 1)})", "", v.get("summary") or "", ""]
        ms = v.get("mastery") or {}
        if ms.get("task"):
            lines += [f"**Mastery task:** {ms['task']}", "",
                      f"**Score:** {ms.get('score') or '-'}. {ms.get('reason', '')}", ""]
        for i, pr in enumerate(v.get("problems", [])[:5], 1):
            lines.append(f"{i}. **{pr.get('problem', '')}** (turn {pr.get('turn', '?')}). Fix: {pr.get('fix', '')}")
    (out_base / "report.md").write_text("\n".join(lines) + "\n")
    (out_base / "summary.json").write_text(json.dumps(verdicts, indent=2, ensure_ascii=False))
    return out_base / "report.md"


PROBE_Q = ("Do not start a lesson and do not use tools. Answer with one JSON object only: "
           '{"commands": [slash commands you have that start with /deepend:], '
           '"tutor_skill": true or false (is the skill deepend:tutor available?), '
           '"deepend_mcp": true or false (do you have MCP tools from a server named deepend?), '
           '"other_mcp_servers": [names of every other MCP server you have]}')
ISOLATION_FILE = sandbox.HARNESS_HOME / "isolation.txt"


def saved_isolation():
    try:
        v = ISOLATION_FILE.read_text().strip()
        return v if v in ISOLATION else None
    except OSError:
        return None


async def probe(course, args, printer):
    """Try the isolation settings from strict to none. Save the first one where deepend loads completely."""
    persona = P.PERSONAS["maya"]
    out_base = Path(args.out).expanduser() / ("probe-" + time.strftime("%Y%m%d-%H%M%S"))
    sb = sandbox.make(out_base, course, persona, "probe", bin_first=REPO / "bin")
    modes = [args.isolation] if args.isolation_given else list(ISOLATION)
    for mode in modes:
        flags = tutor_flags(REPO, sb, args.tutor_model, args.effort, mode)
        try:
            r = await ask(PROBE_Q, flags=flags, cwd=sb.anywhere, env=tutor_env(sb, mode), timeout=300)
        except Exception as e:
            printer(f"isolation {mode}: claude error: {e}")
            continue
        try:
            d = json.loads(r.text[r.text.index("{"):r.text.rindex("}") + 1])
        except ValueError:
            printer(f"isolation {mode}: answer is not JSON: {r.text[:300]}")
            continue
        ok = bool(d.get("commands")) and d.get("tutor_skill") is True and d.get("deepend_mcp") is True
        printer(f"isolation {mode}: commands {len(d.get('commands') or [])}, tutor skill {d.get('tutor_skill')}, "
                f"deepend MCP {d.get('deepend_mcp')}, other MCP servers {d.get('other_mcp_servers') or 'none'} "
                f"(${r.cost:.3f}, {r.seconds:.0f} s)")
        if ok:
            ISOLATION_FILE.parent.mkdir(parents=True, exist_ok=True)
            ISOLATION_FILE.write_text(mode + "\n")
            printer(f"OK: deepend loads with isolation '{mode}'. Saved; test runs use it.")
            return 0
    printer("FAIL: deepend did not load in any isolation setting. Paste this output to Claude.")
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m usertest.run", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--course", help="a prepared course folder, or its name in your library")
    ap.add_argument("--persona", default="maya", help="'all' or a comma list (default: maya)")
    ap.add_argument("--journey", default=None, help="first_session, next_day, in_course_folder (default: each persona's own)")
    ap.add_argument("--turns", type=int, default=14, help="learner turns per window (default: 14)")
    ap.add_argument("--budget", type=float, default=4.0,
                    help="US dollars per learner and window, as claude reports it (default: 4)")
    ap.add_argument("--parallel", type=int, default=1, help="learners at the same time (default: 1)")
    ap.add_argument("--repeat", type=int, default=0,
                    help="runs for each learner, to lower the effect of chance (default: 1, with --suite: 2)")
    ap.add_argument("--tutor-model", default="sonnet")
    ap.add_argument("--effort", default="medium", help="tutor effort, like a Claude Pro learner (default: medium)")
    ap.add_argument("--learner-model", default="sonnet")
    ap.add_argument("--judge-model", default="opus")
    ap.add_argument("--isolation", choices=list(ISOLATION), default=None,
                    help="strict, clean, or none (default: the one --probe saved, else strict)")
    ap.add_argument("--out", default=str(sandbox.HARNESS_HOME / "runs"))
    ap.add_argument("--probe", action="store_true", help="one cheap call that checks the plugin loads")
    ap.add_argument("--suite", action="store_true",
                    help="everything in one go: probe (if needed), all learners, 3 at a time, report, notification")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)

    def printer(msg):
        print(f"usertest: {msg}", flush=True)

    if args.list:
        for p in P.PERSONAS.values():
            print(f"{p.id:6} {p.summary} · {p.session_minutes} min · journey {p.journey}")
        for j in JOURNEYS.values():
            print(f"journey {j['id']}: {j['desc']}")
        return 0
    course = resolve_course(args.course)
    args.isolation_given = args.isolation is not None
    args.isolation = args.isolation or saved_isolation() or "strict"
    if args.probe:
        return asyncio.run(probe(course, args, printer))
    if args.suite:
        args.persona = "all"
        args.parallel = max(args.parallel, 3)
        args.repeat = args.repeat or 2
        if not saved_isolation():
            printer("no saved isolation setting: running the probe first.")
            if asyncio.run(probe(course, args, printer)) != 0:
                notify("deepend user test", "Probe failed. Nothing else ran.")
                return 1
            args.isolation = saved_isolation()
    printer(f"tutor isolation: {args.isolation}" + ("" if saved_isolation() else " (not probed yet: run --probe first)"))

    runs_dir = Path(args.out).expanduser()
    out_base = runs_dir / time.strftime("%Y%m%d-%H%M%S")
    out_base.mkdir(parents=True)
    args.repeat = max(1, args.repeat)
    people = P.get(args.persona)
    if args.journey and args.journey not in JOURNEYS:
        raise SystemExit(f"unknown journey {args.journey!r}. Known: {', '.join(JOURNEYS)}")

    async def all_runs():
        sem = asyncio.Semaphore(max(1, args.parallel))

        async def one(p, rep):
            async with sem:
                return await run_one(p, JOURNEYS[args.journey or p.journey], course, out_base, args, printer, rep)
        return await asyncio.gather(*(one(p, rep) for rep in range(1, args.repeat + 1) for p in people))

    printer(f"{len(people)} learners, {len(people) * args.repeat} runs, course {course.name}. Results: {out_base}")
    verdicts = asyncio.run(all_runs())
    report = write_report(out_base, verdicts, previous_run(runs_dir, out_base))
    total = sum(v.get("metrics", {}).get("cost_usd_total", 0) for v in verdicts)
    latest = runs_dir / "latest"
    try:
        if latest.is_symlink() or latest.exists():
            latest.unlink()
        latest.symlink_to(out_base, target_is_directory=True)
    except OSError:
        pass
    passed = sum(len(v["passed"]) for v in verdicts)
    printer(f"done. Report: {report}. Total cost ${total:.2f}.")
    notify("deepend user test", f"Done: {len(verdicts)} learners, {passed} of "
                                f"{len(verdicts) * len(rubric.CRITERIA_IDS)} checks passed, ${total:.2f}.")
    return 0


def notify(title, text):
    """One quiet desktop notification at the end (macOS). Silent elsewhere."""
    if sys.platform != "darwin" or os.environ.get("USERTEST_CLAUDE"):
        return
    import subprocess
    msg = text.replace('"', "'")
    subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{title}"'],
                   capture_output=True, check=False)


if __name__ == "__main__":
    sys.exit(main())
