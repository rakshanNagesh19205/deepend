"""Usage awareness, so deepend takes only the share of the Claude limit that the learner agreed to.

Sources (all zero tokens):
- The Claude Code status line receives the account's 5-hour and 7-day usage percentages and reset
  times (Pro and Max plans). `deepend statusline` saves them to <home>/.usage.json.
- Every `claude -p` call returns its token counts. deepend logs them to <home>/.usage-log.jsonl.
- Comparing the two over time gives a rough "percent of the 5-hour window per weighted token" rate
  for this learner's plan. Until there is data, deepend uses a careful default and says so.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from .store import course_dir, iter_lectures, read_json, write_json

USAGE_FILE = ".usage.json"
HISTORY_FILE = ".usage-history.jsonl"
LOG_FILE = ".usage-log.jsonl"

# Price-like weights, so one number describes a call: output costs more than input, cache reads less.
W_IN, W_OUT, W_CACHE_READ, W_CACHE_WRITE = 1.0, 5.0, 0.1, 1.25
TOKENS_PER_WORD = 1.35
# Careful default until this learner has calibration data: share of a Pro 5-hour window per 1M weighted tokens.
DEFAULT_PCT_PER_MWT = {"pro": 60.0, "max": 12.0}

PACES = {
    "miserly": {"share": 0.20, "label": "Miserly", "why": "uses at most 20% of what is left in each 5-hour window"},
    "balanced": {"share": 0.45, "label": "Balanced", "why": "uses up to about half of what is left"},
    "fast": {"share": 0.85, "label": "Fast", "why": "finishes in as few runs as possible; little left for other work"},
}
WEEKLY_CAP = 70.0  # above this weekly percentage, deepend only does tiny runs


def weighted(u: dict) -> float:
    return (u.get("input_tokens", 0) * W_IN + u.get("output_tokens", 0) * W_OUT
            + u.get("cache_read_input_tokens", 0) * W_CACHE_READ
            + u.get("cache_creation_input_tokens", 0) * W_CACHE_WRITE)


# ---------------------------------------------------------------- recording

def record_rate_limits(root: Path, session: dict) -> None:
    rl = (session or {}).get("rate_limits") or {}
    snap = {k: rl[k] for k in ("five_hour", "seven_day") if isinstance(rl.get(k), dict)}
    if not snap:
        return
    snap["seen"] = time.time()
    old = read_json(Path(root) / USAGE_FILE, {}) or {}
    changed = any((old.get(k) or {}).get("used_percentage") != snap[k].get("used_percentage") for k in snap)
    try:
        write_json(Path(root) / USAGE_FILE, snap)
        if changed:
            with open(Path(root) / HISTORY_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(snap) + "\n")
    except OSError:
        pass


def log_call(root: Path, job: str, model: str, usage: dict) -> None:
    if not usage:
        return
    row = {"t": time.time(), "job": job, "model": model, "wt": round(weighted(usage)),
           **{k: usage.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                           "cache_creation_input_tokens")}}
    try:
        with open(Path(root) / LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    except OSError:
        pass


def current(root: Path) -> dict:
    """Latest usage snapshot, with windows whose reset time has passed dropped."""
    snap = read_json(Path(root) / USAGE_FILE, {}) or {}
    now = time.time()
    out = {}
    for k in ("five_hour", "seven_day"):
        w = snap.get(k)
        if w and (not w.get("resets_at") or w["resets_at"] > now):
            out[k] = w
    if out:
        out["seen"] = snap.get("seen")
    return out


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return rows


def calibration(root: Path, profile: str = "pro") -> dict:
    """Percent of the 5-hour window per 1M weighted tokens. Other Claude use in the same window makes
    this estimate too high, which errs on the careful side."""
    hist = [h for h in _jsonl(Path(root) / HISTORY_FILE) if h.get("five_hour")]
    calls = _jsonl(Path(root) / LOG_FILE)
    rates = []
    for a, b in zip(hist, hist[1:]):
        fa, fb = a["five_hour"], b["five_hour"]
        if fa.get("resets_at") != fb.get("resets_at"):
            continue
        dp = (fb.get("used_percentage") or 0) - (fa.get("used_percentage") or 0)
        wt = sum(c["wt"] for c in calls if a["seen"] < c["t"] <= b["seen"])
        if dp > 0 and wt > 20_000:
            rates.append(dp / (wt / 1e6))
    if len(rates) >= 2:
        rates.sort()
        return {"pct_per_mwt": rates[len(rates) // 2], "samples": len(rates), "source": "measured"}
    return {"pct_per_mwt": DEFAULT_PCT_PER_MWT.get(profile, 60.0), "samples": len(rates), "source": "default"}


# ---------------------------------------------------------------- estimate

def estimate(root: Path, slug: str, cfg: dict) -> dict:
    course = read_json(course_dir(root, slug) / "course.json")
    done = {p.stem for p in (course_dir(root, slug) / "lectures").glob("L*.json")} \
        if (course_dir(root, slug) / "lectures").exists() else set()
    todo, words_left, lectures = [], 0, 0
    for _, lec in iter_lectures(course):
        lectures += 1
        w = sum(len(s["text"].split()) for s in lec["segments"])
        if lec["id"] not in done and w >= int(cfg.get("min_words", 60)):
            todo.append(w)
            words_left += w
    per = max(1, int(cfg.get("lectures_per_call", 4)))
    patch = cfg.get("digest_mode", "patch") == "patch"
    digest_calls = math.ceil(len(todo) / per) if patch else len(todo)
    overhead = 1500
    digest_wt = (words_left * TOKENS_PER_WORD + digest_calls * overhead) * W_IN \
        + (len(todo) * 350 if patch else words_left * TOKENS_PER_WORD + len(todo) * 350) * W_OUT
    n_projects = max(2, round(lectures / 10)) + 1
    plan_done = (course_dir(root, slug) / "projects.json").exists()
    plan_wt = 0 if plan_done else (lectures * 70 + 1500) * W_IN + n_projects * 200 * W_OUT
    total_words = sum(len(s["text"].split()) for _, lec in iter_lectures(course) for s in lec["segments"])
    spec_wt_each = (min(total_words / max(1, n_projects), 30_000) * TOKENS_PER_WORD + 4000) * W_IN + 6000 * W_OUT
    return {"course": slug, "title": course["title"], "lectures": lectures, "lectures_left": len(todo),
            "words_left": words_left,
            "steps": {"digest": {"calls": digest_calls, "wt": round(digest_wt)},
                      "plan": {"calls": 0 if plan_done else 1, "wt": round(plan_wt)},
                      "specs": {"calls": n_projects, "wt": round(spec_wt_each * n_projects),
                                "each_wt": round(spec_wt_each), "when": "one at a time, during learning"
                                if cfg.get("jit_specs") else "now"}},
            "prep_calls": digest_calls + (0 if plan_done else 1),
            "prep_wt": round(digest_wt + plan_wt)}


def plan_runs(root: Path, est: dict, cfg: dict, pace: str = "miserly") -> dict:
    """How many calls to make now, and how many runs in total, for a pace."""
    share = PACES[pace]["share"]
    cal = calibration(root, cfg.get("profile", "pro"))
    use = current(root)
    five = (use.get("five_hour") or {}).get("used_percentage")
    week = (use.get("seven_day") or {}).get("used_percentage")
    calls = max(1, est["prep_calls"])
    pct_per_call = cal["pct_per_mwt"] * (est["prep_wt"] / calls) / 1e6 if est["prep_wt"] else 0.5
    left5 = 100 - five if five is not None else 100
    budget_pct = left5 * share
    if week is not None and week >= WEEKLY_CAP:
        budget_pct = min(budget_pct, 3.0)
    calls_now = max(1, min(calls, int(budget_pct / pct_per_call))) if pct_per_call else calls
    per_window = max(1, int(100 * share / pct_per_call)) if pct_per_call else calls
    runs = 1 + math.ceil(max(0, calls - calls_now) / per_window)
    return {"pace": pace, "label": PACES[pace]["label"], "why": PACES[pace]["why"],
            "calls_now": calls_now, "pct_now": round(calls_now * pct_per_call, 1),
            "runs": runs, "pct_total": round(calls * pct_per_call, 1),
            "spec_pct_each": round(cal["pct_per_mwt"] * est["steps"]["specs"]["each_wt"] / 1e6, 1),
            "usage": {"five_hour": five, "seven_day": week,
                      "five_hour_resets": (use.get("five_hour") or {}).get("resets_at"),
                      "seven_day_resets": (use.get("seven_day") or {}).get("resets_at")},
            "rate_source": cal["source"], "weekly_guard": week is not None and week >= WEEKLY_CAP}


def options(root: Path, slug: str, cfg: dict) -> dict:
    est = estimate(root, slug, cfg)
    return {"estimate": est, "options": [plan_runs(root, est, cfg, p) for p in ("miserly", "balanced", "fast")]}


def set_pace(root: Path, slug: str, pace: str) -> None:
    if pace not in PACES:
        raise SystemExit(f"Unknown pace '{pace}'. Use: {', '.join(PACES)}")
    write_json(course_dir(root, slug) / "pace.json", {"pace": pace, "set": time.strftime("%Y-%m-%d")})


def calls_for_run(root: Path, slug: str, cfg: dict) -> int:
    """max_calls_per_run = "auto": size this run from the chosen pace and the current usage."""
    pace = (read_json(course_dir(root, slug) / "pace.json", {}) or {}).get("pace", "miserly")
    return plan_runs(root, estimate(root, slug, cfg), cfg, pace)["calls_now"]


def fmt_reset(ts) -> str:
    if not ts:
        return "unknown"
    return time.strftime("%a %I:%M %p", time.localtime(ts)).replace(" 0", " ")
