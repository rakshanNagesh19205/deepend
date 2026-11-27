"""Live progress page on this computer (http://127.0.0.1:<port>). Zero tokens.

A long job (export, prepare, spec) opens this page in the browser when it starts. The page reads
<home>/.status.json every 2 seconds and shows: the step, a progress bar, the time left, the last sign of
life, warnings with what to do, the plan usage, and a list of what happened. The server stops by itself
10 minutes after the job ends. `deepend watch` opens the page by hand.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import status

FILE = ".watch.json"
IDLE_EXIT_S = 600       # stop this long after the job ends
NEVER_RAN_EXIT_S = 1800  # stop if no job runs at all for this long

NEXT = {
    "export": "Then deepend saves the course and asks you to choose a pace.",
    "import": "Next: choose a pace in Claude Code.",
    "prepare": "Then deepend plans your projects. Claude Code tells you when the course is ready.",
    "spec": "Then the project spec appears in Claude Code.",
}


def _info(root: Path) -> dict:
    try:
        return json.loads((Path(root) / FILE).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api", timeout=1) as r:
            return r.status == 200
    except Exception:
        return False


def url(root: Path) -> str | None:
    info = _info(root)
    port = info.get("port")
    if port and status.alive(info.get("pid")) and _answers(port):
        return f"http://127.0.0.1:{port}/"
    return None


def ensure(root: Path, open_browser: bool = True) -> str | None:
    """Start the page server for this workspace if it does not run, and open the page once for each job.
    Never raises: progress display must never break a job."""
    if os.environ.get("DEEPEND_NO_WATCH") == "1":
        return None
    try:
        from .store import load_config
        try:
            if not load_config(Path(root)).get("progress_page", True):
                return None
        except SystemExit:
            pass
        u = url(root)
        if not u:
            subprocess.Popen([sys.executable, "-m", "deepend", "--home", str(root), "watch", "--serve"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                             cwd=str(root), **_detached())
            for _ in range(30):
                time.sleep(0.2)
                u = url(root)
                if u:
                    break
        if u and open_browser and os.environ.get("DEEPEND_NO_BROWSER") != "1":
            info = _info(root)
            job_start = status.read(root).get("started")
            if info.get("opened_for") != job_start:
                webbrowser.open(u)
                info["opened_for"] = job_start
                (Path(root) / FILE).write_text(json.dumps(info), encoding="utf-8")
        return u
    except Exception:
        return None


def _detached() -> dict:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    return {"start_new_session": True}


def snapshot(root: Path, events: list) -> dict:
    s = status.read(root)
    now = time.time()
    try:
        from .usage import current
        usage = current(root)
    except Exception:
        usage = {}
    return {"status": s, "health": status.health(s, now) if s else "none", "eta": status.eta(s, now) if s else None,
            "line": status.line(root, now), "now": now, "usage": usage, "events": events[-40:],
            "next": NEXT.get(s.get("job", ""), ""), "workspace": str(root)}


class _Events:
    """What happened, kept by the server: job starts, step changes, every 10%, warnings, and results."""

    def __init__(self):
        self.items, self.key, self.pct, self.warned = [], None, -1, set()

    def add(self, text: str, level: str = "info"):
        self.items.append({"t": time.time(), "text": text, "level": level})

    def observe(self, s: dict):
        if not s:
            return
        key = (s.get("job"), s.get("started"), s.get("state"), s.get("phase"))
        if key != self.key:
            if s.get("state") == "running":
                self.add(f"{s.get('job')}: {s.get('phase')}")
            elif s.get("state") == "ok":
                self.add(f"✅ {s.get('job')}: {s.get('note', '')}", "done")
            else:
                self.add(f"⏸️ {s.get('job')} stopped: {s.get('note', '')}", "warn")
            self.key, self.pct = key, -1
        if s.get("state") == "running" and s.get("total"):
            pct = int(100 * (s.get("done") or 0) / s["total"]) // 10 * 10
            if pct > self.pct and pct > 0:
                self.pct = pct
                self.add(f"{s.get('done')}/{s.get('total')} done ({pct}%)")
        h = status.health(s)
        wkey = (s.get("started"), h)
        if h in ("slow", "dead") and wkey not in self.warned:
            self.warned.add(wkey)
            self.add("No sign of life from the job." if h == "slow" else "The job ended without a result.", "warn")


def serve(root: Path, port: int = 0) -> None:
    root = Path(root)
    events = _Events()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.startswith("/api"):
                body = json.dumps(snapshot(root, events.items)).encode()
                ctype = "application/json"
            else:
                body = PAGE.encode()
                ctype = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    info = _info(root)
    info.update({"port": httpd.server_address[1], "pid": os.getpid()})
    (root / FILE).write_text(json.dumps(info), encoding="utf-8")

    def watcher():
        started, last_running = time.time(), None
        while True:
            s = status.read(root)
            events.observe(s)
            if s.get("state") == "running" and status.health(s) != "dead":
                last_running = time.time()
            idle = time.time() - (last_running or started)
            if (last_running and idle > IDLE_EXIT_S) or (not last_running and idle > NEVER_RAN_EXIT_S):
                httpd.shutdown()
                return
            time.sleep(2)

    threading.Thread(target=watcher, daemon=True).start()
    httpd.serve_forever()


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>deepend</title>
<style>
:root{--bg:#141517;--card:#1e1f22;--text:#eceef1;--dim:#9aa0a6;--accent:#a435f0;--ok:#3fb950;--warn:#d29922;--bad:#f85149}
@media (prefers-color-scheme: light){:root{--bg:#f6f7f9;--card:#fff;--text:#1c1d1f;--dim:#5f6368}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:720px;margin:0 auto;padding:28px 20px}
.brand{color:var(--dim);font-size:14px;letter-spacing:.04em}
h1{font-size:28px;margin:6px 0 2px}
.sub{color:var(--dim);margin:0 0 18px}
.card{background:var(--card);border-radius:12px;padding:18px 20px;margin:14px 0;box-shadow:0 1px 3px rgba(0,0,0,.15)}
.bar{height:14px;border-radius:7px;background:rgba(127,127,127,.25);overflow:hidden}
.bar>div{height:100%;background:var(--accent);width:0;transition:width .6s}
.row{display:flex;justify-content:space-between;gap:12px;margin-top:10px;color:var(--dim);font-size:15px}
.alive{display:inline-flex;align-items:center;gap:8px}
.dot{width:10px;height:10px;border-radius:50%;background:var(--ok);animation:p 1.6s infinite}
@keyframes p{50%{opacity:.35}}
.warn{border-left:5px solid var(--warn)}.bad{border-left:5px solid var(--bad)}.done{border-left:5px solid var(--ok)}
.next{font-size:15px}.muted{color:var(--dim)}
.usage{display:grid;grid-template-columns:110px 1fr 70px;gap:8px 12px;align-items:center;font-size:15px}
ul{list-style:none;padding:0;margin:0}li{padding:6px 0;border-bottom:1px solid rgba(127,127,127,.15);font-size:15px}
li time{color:var(--dim);margin-right:10px;font-variant-numeric:tabular-nums}
.big{font-size:44px;line-height:1}
</style></head><body><main>
<div class="brand">DEEPEND · LIVE PROGRESS · <span id="ws"></span></div>
<h1 id="title">Connecting…</h1><p class="sub" id="phase"></p>
<div class="card" id="progress"><div class="bar"><div id="fill"></div></div>
<div class="row"><span id="count"></span><span id="left"></span></div>
<div class="row"><span class="alive" id="alive"></span><span id="elapsed"></span></div>
<div class="row"><span id="waiting"></span></div></div>
<div class="card" id="alert" hidden></div>
<div class="card next" id="nextcard"><b>What happens next</b><div id="next" class="muted"></div></div>
<div class="card"><b>Your Claude plan</b><div class="usage" id="usage" style="margin-top:10px"></div></div>
<div class="card"><b>What happened</b><ul id="events"></ul></div>
<p class="muted" style="font-size:13px">This page updates every 2 seconds. You can close it at any time: the work goes on.</p>
</main><script>
const $=id=>document.getElementById(id);
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const mmss=s=>{s=Math.max(0,Math.round(s));const m=Math.floor(s/60);return m>=60?`${Math.floor(m/60)} h ${m%60} min`:m?`${m} min ${String(s%60).padStart(2,'0')} s`:`${s} s`};
const clock=t=>new Date(t*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
function bar(p){return `<div class="bar"><div style="width:${Math.min(100,p||0)}%"></div></div>`}
async function tick(){
  let d; try{d=await (await fetch('/api',{cache:'no-store'})).json()}catch(e){$('title').textContent='The progress page lost its connection';$('phase').textContent='The job may still run. Check the status line in Claude Code.';return}
  const s=d.status||{}, now=d.now; $('ws').textContent=d.workspace;
  const running=s.state==='running', h=d.health;
  const pct=s.total?Math.round(100*(s.done||0)/s.total):(running?0:100);
  $('fill').style.width=(running?pct:100)+'%';
  if(!s.job){$('title').textContent='No job runs now';$('phase').textContent='Start a course in Claude Code with /deepend:add.';}
  else if(running){$('title').textContent=(h==='dead'?'⏸️ ':'')+s.job.charAt(0).toUpperCase()+s.job.slice(1)+': '+(s.phase||'');$('phase').textContent=s.note||'';}
  else{$('title').textContent=(s.state==='ok'?'✅ ':'⏸️ ')+s.job+(s.state==='ok'?' finished':' stopped');$('phase').textContent=s.note||'';}
  document.title=(running?`(${pct}%) `:(s.state==='ok'?'✅ ':'⏸️ '))+'deepend';
  $('count').textContent=s.total?`${s.done||0} of ${s.total} (${pct}%)`:'';
  $('left').textContent=running&&d.eta?`about ${mmss(d.eta)} left`:'';
  $('elapsed').textContent=s.started?`running for ${mmss((running?now:s.updated)-s.started)}`:'';
  const age=now-(s.updated||now);
  $('alive').innerHTML=running?(h==='ok'?`<span class="dot"></span>last sign of life ${mmss(age)} ago`:`last sign of life ${mmss(age)} ago`):'';
  $('waiting').textContent=running?(s.waiting||''):'';
  const a=$('alert'); a.hidden=true; a.className='card';
  if(running&&h==='dead'){a.hidden=false;a.className='card bad';a.innerHTML='<b>The job ended without a result.</b><br>The work it finished is saved. In Claude Code, say "continue" to run it again.'}
  else if(running&&h==='slow'){a.hidden=false;a.className='card warn';a.innerHTML=`<b>No sign of life for ${mmss(age)}.</b><br>The computer may be asleep, or the job is stuck. If this stays, say "how is it going" in Claude Code.`}
  else if(running&&/longest ([5-9]|\d\d)m/.test(s.waiting||'')){a.hidden=false;a.className='card warn';a.innerHTML='<b>Claude is slow to answer.</b><br>This often happens when your 5-hour window is nearly full. deepend waits up to 8 minutes, then stops and saves its work.'}
  else if(!running&&s.state==='ok'){a.hidden=false;a.className='card done';a.innerHTML=`<span class="big">✅</span> <b>${esc(s.note||'Done')}</b>`}
  else if(!running&&s.state==='stopped'){a.hidden=false;a.className='card warn';a.innerHTML=`<b>Stopped.</b> ${esc(s.note)}<br>Everything finished so far is saved.`}
  $('next').textContent=running?(d.next||''):(s.state==='ok'?'Go back to Claude Code.':'Go back to Claude Code. It tells you when the job can continue.');
  const u=d.usage||{}, rows=[];
  for(const [k,label] of [['five_hour','5-hour window'],['seven_day','This week']]){const w=u[k]; if(w) rows.push(`<span>${label}</span>${bar(w.used_percentage)}<span>${Math.round(w.used_percentage)}%${w.resets_at?' · '+clock(w.resets_at):''}</span>`)}
  $('usage').innerHTML=rows.length?rows.join(''):'<span class="muted" style="grid-column:1/-1">Not seen yet. Claude Code shows it after your next message.</span>';
  $('events').innerHTML=(d.events||[]).slice().reverse().map(e=>`<li><time>${clock(e.t)}</time>${esc(e.text)}</li>`).join('')||'<li class="muted">Nothing yet.</li>';
}
tick(); setInterval(tick,2000);
</script></body></html>
"""
