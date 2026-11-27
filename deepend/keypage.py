"""A small page on this computer (http://127.0.0.1:<port>) where the learner pastes a key.

The key goes from the browser straight to ~/.deepend/keys.json. It never goes through the chat, so Claude
never sees it. The page accepts one save, from this computer only, with a one-time token in the address.
"""
from __future__ import annotations

import html
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import keys

INFO = {
    "firecrawl": {
        "name": "Firecrawl",
        "signup": "https://www.firecrawl.dev/app/api-keys",
        "why": "Free, with no credit card. It helps deepend find more of the good pages on big docs sites, "
               "and it gives you your own free limit of 1,000 pages each month.",
    },
}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>deepend: {name} key</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;color:#37352f;
background:#fff;max-width:560px;margin:56px auto;padding:0 20px}}
h1{{font-size:24px;margin:0 0 8px}} p{{margin:8px 0}} ol{{padding-left:22px}}
.box{{background:#f7f6f3;border-radius:8px;padding:16px 18px;margin:20px 0}}
input{{width:100%;box-sizing:border-box;font:15px monospace;padding:10px;border:1px solid #d3d1cb;border-radius:6px}}
button{{margin-top:12px;font:15px inherit;padding:9px 18px;border:0;border-radius:6px;background:#37352f;color:#fff;
cursor:pointer}} .ok{{color:#0f7b6c}} .err{{color:#c4554d}} a{{color:#37352f}}
</style></head><body>
<h1>Save your free {name} key</h1>
<p>{why}</p>
<div class="box"><ol>
<li>Open <a href="{signup}" target="_blank" rel="noopener">{signup}</a> and sign up (free, no credit card).</li>
<li>Copy your API key. It starts with <code>fc-</code>.</li>
<li>Paste it below and click Save.</li></ol></div>
{msg}
<form method="post" action="/save?t={token}" autocomplete="off">
<input type="password" name="key" placeholder="fc-..." autofocus aria-label="{name} key">
<button type="submit">Save</button></form>
<p style="font-size:14px;color:#787774">The key stays on this computer, in ~/.deepend/keys.json. It never goes
into the chat or into a course folder.</p>
</body></html>"""

DONE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>deepend: saved</title>
<style>body{{font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;color:#37352f;
max-width:560px;margin:56px auto;padding:0 20px}}</style></head><body>
<h1>Saved</h1><p>deepend now uses your free {name} account. You can close this tab and go back to Claude Code.</p>
</body></html>"""


def run(service: str, open_browser: bool = True, timeout: int = 600, port: int = 0) -> bool:
    info = INFO[service]
    token = secrets.token_urlsafe(16)
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):   # no request log: nothing about the key reaches a terminal or a file
            pass

        def _send(self, code: int, body: str) -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def _form(self, msg: str = "", code: int = 200) -> None:
            self._send(code, PAGE.format(token=token, msg=msg, **{k: html.escape(v) for k, v in info.items()}))

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if q.get("t") != [token]:
                return self._send(403, "Open the address that deepend printed.")
            self._form()

        def do_POST(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if q.get("t") != [token] or urllib.parse.urlsplit(self.path).path != "/save":
                return self._send(403, "Open the address that deepend printed.")
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            form = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
            value = (form.get("key") or [""])[0].strip()
            if not keys.looks_valid(service, value):
                return self._form('<p class="err">That does not look like a Firecrawl key. '
                                  'It starts with <code>fc-</code>. Copy it again and paste it.</p>', 400)
            keys.put(service, value)
            self._send(200, DONE.format(name=html.escape(info["name"])))
            done.set()

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/?t={token}"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"Open this page to save your free {info['name']} key: {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    ok = done.wait(timeout)
    httpd.shutdown()
    print(f"Saved. deepend now uses your free {info['name']} account." if ok
          else f"No key was saved. Run again when you are ready: deepend key {service}")
    return ok
