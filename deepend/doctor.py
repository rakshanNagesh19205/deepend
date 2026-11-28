"""deepend doctor: check everything deepend needs, and print one fix for each problem.

Required items fail the check. Optional items only warn: each one enables one feature.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__

OK, WARN, FAIL = "✅", "⚠️ ", "❌"


def _run(cmd: list[str], timeout: int = 15) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None


NOTION_ADD = "claude mcp add --scope user --transport http notion https://mcp.notion.com/mcp"
FIRECRAWL_ADD = "claude mcp add --scope user --transport http firecrawl https://mcp.firecrawl.dev/v2/mcp"


def _mcp_servers(root: Path) -> str:
    """Lower-case text that names the MCP servers Claude Code knows: `claude mcp list` (it also shows the
    connectors of your Claude account), else the config files."""
    text = ""
    claude = shutil.which("claude")
    if claude:
        r = _run([claude, "mcp", "list"], timeout=60)
        if r and r.returncode == 0:
            text += r.stdout
    for f in (Path.home() / ".claude.json", root / ".mcp.json"):
        try:
            text += f.read_text(encoding="utf-8")
        except OSError:
            pass
    return text.lower()


def _last_call_context(root: Path) -> int | None:
    """Input tokens (all kinds) of the last logged model call, or None."""
    try:
        lines = (root / ".usage-log.jsonl").read_text(encoding="utf-8").splitlines()
        row = json.loads(lines[-1])
    except (OSError, IndexError, ValueError):
        return None
    return sum(int(row.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens",
                                               "cache_creation_input_tokens"))


def checks(root: Path) -> list[dict]:
    out = []

    def add(level, name, detail, fix=""):
        out.append({"level": level, "name": name, "detail": detail, "fix": fix})

    v = sys.version_info
    add(OK if v >= (3, 10) else FAIL, "Python", f"{v.major}.{v.minor}",
        "Install Python 3.10 or later, or install uv (https://docs.astral.sh/uv/) and use the plugin.")
    add(OK, "deepend", f"version {__version__}")
    add(OK if importlib.util.find_spec("mcp") else FAIL, "MCP library", "mcp",
        'Run: pip install -e ".[youtube]" in the deepend folder.')

    claude = shutil.which("claude")
    if claude:
        r = _run([claude, "--version"])
        ver = (r.stdout.strip() if r and r.returncode == 0 else "unknown")
        h = _run([claude, "--help"])
        effort = bool(h and "--effort" in h.stdout)
        safe = bool(h and "--safe-mode" in h.stdout)
        note = "" if effort and safe else (" (no --effort flag)" if not effort else " (no --safe-mode flag)")
        add(OK if effort and safe else WARN, "Claude Code", ver + note,
            "" if effort and safe else "Update Claude Code: run claude update. Older versions make each "
            "pipeline call carry your own plugins, skills, and MCP servers, which costs much more usage.")
    else:
        add(FAIL, "Claude Code", "not found", "Install Claude Code and sign in with a Claude Pro plan or higher.")

    ctx = _last_call_context(root)
    if ctx is not None:
        heavy = ctx > 40_000
        add(WARN if heavy else OK, "Pipeline call size", f"about {ctx:,} input tokens in the last model call",
            "Each call carries your own Claude Code setup (plugins, skills, MCP servers). Run: claude update"
            if heavy else "")

    pkg = Path(__file__).resolve()
    synced = [d for d in ("Desktop", "Documents") if str(pkg).startswith(str(Path.home() / d) + "/")]
    if synced and sys.platform == "darwin":
        add(WARN, "Install folder", f"deepend runs from ~/{synced[0]}",
            "iCloud can hide files in ~/Desktop and ~/Documents and break the install "
            "(\"No module named 'deepend'\"). Make the virtual environment in ~/.venvs/deepend: "
            "see INSTALL.md, step 2.")

    from .store import is_workspace
    from .cli import _plugin_mode
    plugin = _plugin_mode()
    add(OK, "Install", "Claude Code plugin" if plugin else "Python package (pip)")
    if plugin:
        if is_workspace(root):
            add(OK, "Workspace", str(root))
        else:   # a session outside a course folder is normal: each course has its own folder in the library
            try:
                from . import library
                n = len(library.courses())
            except Exception:  # noqa: BLE001
                n = 0
            add(OK, "Courses", f"{n} in your library" if n else
                "none yet: type /deepend:add. Each course gets its own folder in ~/deepend.")
    elif is_workspace(root):
        add(OK, "Workspace", str(root))
        mcp = json.loads((root / ".mcp.json").read_text()) if (root / ".mcp.json").exists() else {}
        cmd = ((mcp.get("mcpServers") or {}).get("deepend") or {}).get("command")
        if cmd and not Path(cmd).exists() and not shutil.which(cmd):
            add(FAIL, "MCP server path", f"{cmd} does not exist", "Run: deepend init --force")
    else:
        add(FAIL, "Workspace", f"{root} is not set up", "Run: deepend init")

    # optional features
    add(OK if shutil.which("yt-dlp") or importlib.util.find_spec("yt_dlp") else WARN, "YouTube import", "yt-dlp",
        "Run: pip install yt-dlp")
    md = importlib.util.find_spec("markitdown") is not None
    add(OK if md else WARN, "Web pages and documents", "MarkItDown" if md else "MarkItDown missing",
        "Run: pip install \"markitdown[pdf,docx,pptx]\" (deepend reads web pages, PDFs, and slides with it)")
    from . import firecrawl, keys
    fc = firecrawl.Client()
    has = keys.source("firecrawl")
    add(OK if has or fc.mode == "self-hosted" else WARN, "Firecrawl account (recommended, free)",
        fc.mode + (", key set" if has else ""),
        "" if has or fc.mode == "self-hosted" else
        "Recommended, free: a Firecrawl account gives you your own limit. Run: deepend key firecrawl")
    gh = shutil.which("gh")
    authed = bool(gh and (r := _run([gh, "auth", "status"])) and r.returncode == 0)
    add(OK if authed else WARN, "GitHub portfolio", "signed in" if authed else ("gh not signed in" if gh else "gh not installed"),
        "Install the GitHub CLI (https://cli.github.com), then run: gh auth login")
    servers = _mcp_servers(root)
    notion = "mcp.notion.com" in servers or re.search(r"(^|\W)notion\W", servers) is not None
    firecrawl = "firecrawl" in servers
    add(OK if notion else WARN, "Notion portfolio (recommended)", "connected" if notion else "not connected",
        "Why: your notes, projects, and progress open everywhere: phone, laptop, and the web. "
        "Notion is free forever when you use it on your own. "
        "Run: claude mcp add --scope user --transport http notion https://mcp.notion.com/mcp  then /mcp in Claude Code and sign in.")
    add(OK, "Firecrawl in the tutor (optional)", "connected" if firecrawl else "not connected",
        f"The tutor can check one docs page during a lesson. Run: {FIRECRAWL_ADD}")
    add(OK if shutil.which("uv") else WARN, "uv", "found" if shutil.which("uv") else "not found",
        "Optional: needed for the Claude Code plugin install. See https://docs.astral.sh/uv/")
    return out


def report(root: Path) -> tuple[str, int]:
    rows = checks(root)
    lines = []
    for r in rows:
        lines.append(f"{r['level']} {r['name']}: {r['detail']}")
        if r["level"] != OK and r["fix"]:
            lines.append(f"     fix: {r['fix']}")
    fails = sum(r["level"] == FAIL for r in rows)
    warns = sum(r["level"] == WARN for r in rows)
    if fails:
        lines.append(f"\nNot ready: fix the {fails} item(s) marked ❌.")
    else:
        lines.append("\nReady." + (f" {warns} optional feature(s) are off; see ⚠️ above." if warns else ""))
    return "\n".join(lines), (1 if fails else 0)
