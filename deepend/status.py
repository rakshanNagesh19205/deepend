"""Live progress for long jobs. Zero tokens. deepend is never silent while it works.

Every long job writes <home>/.status.json, and a heartbeat refreshes it every few seconds while a model call
runs, so "no news" always means "something is wrong". Five places show it:
1. The Claude Code status line (`deepend statusline`, refreshed every 2 seconds).
2. A live progress page on this computer (`deepend watch`, opened in the browser when a long job starts).
3. Claude itself: the plugin monitor (`deepend events --follow`) sends each milestone and warning to Claude,
   which tells the learner in the chat.
4. A small banner inside the browser tab during exports.
5. Silent desktop notifications when a job ends or stalls ("notify": false in config.json turns them off).
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

FILE = ".status.json"
STALE_S = 90          # a running job with no update (no heartbeat) for this long shows a warning
HEARTBEAT_S = 5
SLOW_CALL_S = 300     # a model call this long: one desktop notification
LONG_JOBS = {"export", "prepare", "spec"}   # these open the live progress page
SHOW_DONE_S = 15 * 60  # a finished job stays visible for this long


def _path(root: Path) -> Path:
    return Path(root) / FILE


def read(root: Path) -> dict:
    try:
        return json.loads(_path(root).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write(root: Path, data: dict) -> None:
    p = _path(root)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass  # progress display must never break a job


_lock = threading.Lock()
_inflight: dict = {}   # call id -> (root, start time, label): model calls that run now in this process


def update(root: Path, job: str, phase: str, done: int | None = None, total: int | None = None,
           note: str = "") -> None:
    with _lock:
        old = read(root)
        same = old.get("job") == job and old.get("state") == "running"
        started = old.get("started") if same else time.time()
        rec = {"job": job, "state": "running", "phase": phase, "done": done, "total": total, "note": note,
               "started": started, "updated": time.time(), "pid": os.getpid()}
        if same and old.get("phase") == phase:
            rec["phase_started"] = old.get("phase_started", started)
        else:
            rec["phase_started"] = time.time()
        rec["waiting"] = _waiting_text(root)
        _write(root, rec)
    _set_active(root)
    if not same and job in LONG_JOBS:
        try:
            from .watch import ensure
            ensure(Path(root))
        except Exception:
            pass   # progress display must never break a job


def _waiting_text(root: Path) -> str:
    now = time.time()
    calls = [t for r, t, _ in _inflight.values() if Path(r) == Path(root)]
    if not calls:
        return ""
    longest = int(now - min(calls))
    return (f"waiting for Claude: {len(calls)} call{'s' if len(calls) > 1 else ''}, "
            f"longest {longest // 60}m {longest % 60:02d}s")


def _set_active(root: Path) -> None:
    """Remember the folder of the job that runs now, so a Claude Code session in another folder can follow it."""
    try:
        from .store import state_dir
        (state_dir() / "active.json").write_text(json.dumps({"folder": str(Path(root).resolve()), "t": time.time()}),
                                                 encoding="utf-8")
    except OSError:
        pass


def active_folder(max_age_s: float = 6 * 3600) -> Path | None:
    """The course folder of the latest job, when it ran in the last few hours."""
    try:
        from .store import state_dir
        a = json.loads((state_dir() / "active.json").read_text(encoding="utf-8"))
        if time.time() - a.get("t", 0) < max_age_s and Path(a["folder"]).is_dir():
            return Path(a["folder"])
    except Exception:
        pass
    return None


_slow_told: set = set()


def _beat(root: Path) -> None:
    with _lock:
        s = read(root)
        if s.get("state") != "running":
            return
        s["updated"] = time.time()
        s["pid"] = os.getpid()
        s["waiting"] = _waiting_text(root)
        _write(root, s)
        slow = [cid for cid, (r, t, _) in _inflight.items()
                if Path(r) == Path(root) and time.time() - t > SLOW_CALL_S and cid not in _slow_told]
        _slow_told.update(slow)
    if slow and os.environ.get("DEEPEND_NOTIFY") != "0":
        notify("deepend", "Claude has not answered for 5 minutes. deepend waits up to 8 minutes, "
                          "then stops and saves its work.")


class call:
    """Context manager around one model call: keeps the status alive with a heartbeat while Claude works."""
    _n = 0

    def __init__(self, root: Path | None, label: str = "model call"):
        self.root, self.label = root, label

    def __enter__(self):
        if not self.root:
            return self
        with _lock:
            call._n += 1
            self.id = call._n
            _inflight[self.id] = (self.root, time.time(), self.label)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        _beat(self.root)
        return self

    def _run(self):
        while not self.stop.wait(HEARTBEAT_S):
            _beat(self.root)

    def __exit__(self, *exc):
        if not self.root:
            return False
        self.stop.set()
        with _lock:
            _inflight.pop(self.id, None)
        _beat(self.root)
        return False


def alive(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return True   # unknown: do not claim that it died
    if pid <= 0:
        return False
    if platform.system() == "Windows":
        try:
            r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, timeout=5)
            return str(pid) in r.stdout
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def health(s: dict, now: float | None = None) -> str:
    """'ok', 'slow' (no heartbeat for a while), or 'dead' (the job's process ended without a result)."""
    if s.get("state") != "running":
        return "ok"
    if s.get("pid") and not alive(s["pid"]):
        return "dead"
    age = (now or time.time()) - s.get("updated", 0)
    return "slow" if age > STALE_S else "ok"


def eta(s: dict, now: float | None = None) -> int | None:
    """Seconds left for the current phase, from its speed so far. None when unknown."""
    done, total = s.get("done") or 0, s.get("total") or 0
    t0 = s.get("phase_started") or s.get("started")
    if not total or not t0 or done <= 0 or done >= total:
        return None
    rate = ((now or time.time()) - t0) / done
    return int(rate * (total - done))


def finish(root: Path, job: str, ok: bool, note: str, notify_cfg: bool | None = None) -> None:
    with _lock:
        _write(root, {"job": job, "state": "ok" if ok else "stopped", "phase": "", "note": note,
                      "updated": time.time(), "started": read(root).get("started"), "pid": os.getpid()})
    if notify_cfg is None:
        from .store import load_config
        try:
            notify_cfg = bool(load_config(Path(root)).get("notify", True))
        except SystemExit:
            notify_cfg = True
    if notify_cfg and os.environ.get("DEEPEND_NOTIFY") != "0":
        notify("deepend", f"{job}: {note}")


def notify(title: str, message: str) -> None:
    """Silent desktop notification. Never raises."""
    try:
        if platform.system() == "Darwin" and shutil.which("osascript"):
            m = message.replace('"', "'")[:200]
            subprocess.run(["osascript", "-e", f'display notification "{m}" with title "{title}"'],
                           capture_output=True, timeout=5)
        elif platform.system() == "Windows":
            m = message.replace("'", "").replace('"', "")[:200]
            t = title.replace("'", "")
            ps = ("Add-Type -AssemblyName System.Windows.Forms; $n = New-Object System.Windows.Forms.NotifyIcon; "
                  "$n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true; "
                  f"$n.ShowBalloonTip(6000, '{t}', '{m}', [System.Windows.Forms.ToolTipIcon]::None); "
                  "Start-Sleep -Seconds 7; $n.Dispose()")
            subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        elif platform.system() == "Linux" and shutil.which("notify-send"):
            subprocess.run(["notify-send", title, message[:200]], capture_output=True, timeout=5)
    except Exception:
        pass


def bar(done, total, width: int = 10) -> str:
    if not total:
        return ""
    filled = max(0, min(width, round(width * (done or 0) / total)))
    return "▓" * filled + "░" * (width - filled)


def line(root: Path, now: float | None = None) -> str:
    """One status line for the current job. "" when there is nothing to show."""
    return _job_line(root, now)


def _job_line(root: Path, now: float | None = None) -> str:
    s = read(root)
    if not s:
        return ""
    now = now or time.time()
    age = now - s.get("updated", 0)
    if s.get("state") == "running":
        if age > 6 * 3600:
            return ""
        h = health(s, now)
        if h == "dead":
            return f"deepend · ⏸️ {s['job']} ended without a result · say 'continue' to run it again"
        parts = [f"deepend · {s['job']} · {s.get('phase', '')}"]
        if s.get("total"):
            parts.append(f"{bar(s.get('done'), s['total'])} {s.get('done', 0)}/{s['total']}")
        if s.get("waiting"):
            parts.append(s["waiting"])
        elif s.get("note"):
            parts.append(s["note"])
        mins = int((now - (s.get("started") or now)) // 60)
        parts.append(f"{mins} min")
        left = eta(s, now)
        if left:
            parts.append(f"about {max(1, round(left / 60))} min left")
        if h == "slow":
            parts.append(f"⚠️ no sign of life for {int(age // 60)} min {int(age % 60):02d} s")
        return " · ".join(parts)
    if age > SHOW_DONE_S:
        return ""
    icon = "✅" if s.get("state") == "ok" else "⏸️"
    return f"deepend · {icon} {s['job']}: {s.get('note', '')}"


def statusline_main(root: Path) -> None:
    """Claude Code runs this. It sends session JSON on stdin, including the plan usage (Pro and Max).
    In a session outside a course folder, it shows the latest job of any course."""
    from .store import is_workspace
    if not is_workspace(root):
        root = active_folder() or root
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        if raw.strip():
            from .usage import record_rate_limits
            record_rate_limits(root, json.loads(raw))
    except Exception:
        pass
    print(line(root))


def events(root_arg=None, follow: bool = False, interval: float = 3.0, out=None) -> None:
    """One line for each thing worth telling the learner: a job starts, a step changes, every 25%, a slow
    Claude call, a job that died, and the result. With follow=True this runs until it is stopped: the Claude
    Code plugin runs it as a monitor, so Claude gets each line and tells the learner in the chat."""
    from .store import home, is_workspace
    out = out or sys.stdout
    seen_key, seen_pct, warned, first = None, -1, set(), True

    def say(text):
        out.write("deepend: " + text + "\n")
        out.flush()

    while True:
        root = home(root_arg)
        if not is_workspace(root) and root_arg is None:
            root = active_folder() or root   # a job that runs for a course in another folder
        s = read(root) if is_workspace(root) else {}
        now = time.time()
        if s:
            job, state = s.get("job", "job"), s.get("state")
            key = (job, s.get("started"), state, s.get("phase"))
            fresh = now - s.get("updated", 0) < 60
            if key != seen_key and (not first or state == "running" or fresh):
                where = f" ({Path(root).name})"
                if state == "running":
                    say(f"{job}{where} is running: {s.get('phase', '')}. Tell the learner in one line.")
                elif state == "ok":
                    say(f"{job}{where} finished: {s.get('note', '')}. Tell the learner in one line.")
                else:
                    say(f"{job}{where} stopped: {s.get('note', '')}. Tell the learner why, and when it can continue.")
                seen_pct = -1
            seen_key = key
            if state == "running" and s.get("total"):
                pct = int(100 * (s.get("done") or 0) / s["total"]) // 25 * 25
                if pct > seen_pct:
                    if pct > 0 and seen_pct >= 0:
                        left = eta(s, now)
                        say(f"{job}: {s.get('done')}/{s['total']} done ({pct}%)"
                            + (f", about {max(1, round(left / 60))} min left" if left else "") + ".")
                    seen_pct = pct
            h = health(s, now)
            wkey = (s.get("started"), h)
            if state == "running" and h != "ok" and wkey not in warned:
                warned.add(wkey)
                if h == "dead":
                    say(f"warning: {job} ended without a result. Tell the learner now, and offer to run it again.")
                else:
                    say(f"warning: no sign of life from {job} for {int((now - s.get('updated', now)) // 60)} min. "
                        "Tell the learner now.")
            waiting = s.get("waiting") or ""
            wkey2 = (s.get("started"), "slow-call")
            if state == "running" and "longest" in waiting and wkey2 not in warned:
                try:
                    mins = int(waiting.split("longest ")[1].split("m")[0])
                except (IndexError, ValueError):
                    mins = 0
                if mins >= 4:
                    warned.add(wkey2)
                    say(f"warning: Claude has not answered for {mins} min ({waiting}). Tell the learner: deepend "
                        "waits up to 8 minutes, then stops and saves its work.")
        first = False
        if not follow:
            if not s:
                say("no job yet.")
            return
        time.sleep(interval)
