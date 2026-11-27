"""Your course library: one folder for each course, listed and opened from any terminal.

- `deepend` (in a terminal): lists your courses and opens Claude Code in the one you pick.
- `deepend courses`: the list only. `deepend open <name>`: open one course.
- `/deepend:add` makes the course folder for you, in the library (default ~/deepend).
"""
from __future__ import annotations

import os
import platform
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .store import (DATA, MARKER, LIBRARY_MARKER, course_dir, course_folders, library_dir, list_courses, load_state,
                    read_json, remember_place, slugify, write_text)


def courses() -> list[dict]:
    """One entry for each course: name, title, folder, project progress, and when it was last used."""
    out = []
    for folder in course_folders():
        for slug in list_courses(folder):
            cd = course_dir(folder, slug)
            c = read_json(cd / "course.json", {}) or {}
            pl = read_json(cd / "projects.json", {"projects": []}) or {"projects": []}
            st = load_state(folder, slug).get("projects", {})
            done = sum(1 for p in pl["projects"] if st.get(p["id"], {}).get("status") in ("done", "skipped"))
            stamps = [x.stat().st_mtime for x in (cd / "state.json", cd / "course.json") if x.exists()]
            out.append({"slug": slug, "title": c.get("title", slug), "folder": str(folder),
                        "projects": len(pl["projects"]), "done": done, "ready": bool(pl["projects"]),
                        "last": max(stamps) if stamps else 0, "shared": len(list_courses(folder)) > 1})
    out.sort(key=lambda x: -x["last"])
    return out


def _ago(t: float) -> str:
    if not t:
        return ""
    d = time.time() - t
    if d < 3600:
        return f"{max(1, int(d // 60))} min ago"
    if d < 86400:
        return f"{int(d // 3600)} h ago"
    return f"{int(d // 86400)} days ago"


def table(items: list[dict]) -> str:
    if not items:
        return ("No courses yet. Open Claude Code in any folder and type /deepend:add with a course link.\n"
                f"New course folders go to {library_dir()}.")
    rows = []
    for n, c in enumerate(items, 1):
        prog = f"{c['done']}/{c['projects']} projects" if c["ready"] else "not prepared yet"
        rows.append(f"{n:>2}. {c['title'][:52]:52}  {prog:16}  {_ago(c['last'])}")
    return "\n".join(rows)


def find(name: str | None, items: list[dict] | None = None) -> dict:
    items = items if items is not None else courses()
    if not items:
        raise SystemExit(table(items))
    if not name:
        return items[0]
    if name.isdigit() and 1 <= int(name) <= len(items):
        return items[int(name) - 1]
    key = name.lower()
    hits = [c for c in items if key == c["slug"] or key in c["slug"] or key in c["title"].lower()
            or key == Path(c["folder"]).name.lower()]
    if len(hits) == 1:
        return hits[0]
    raise SystemExit(f"'{name}' matches {len(hits)} courses. Use the number from: deepend courses")


def _inside_claude() -> bool:
    return bool(os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"))


def launch_command(folder: str, prompt: str = "/deepend:learn") -> str:
    return f"cd {shlex.quote(folder)} && claude {shlex.quote(prompt)}"


def open_course(c: dict, new_window: bool | None = None) -> str:
    """Open Claude Code in the course folder and start or resume learning.
    In a terminal: Claude Code starts in this window. Inside Claude Code: a new terminal window opens."""
    folder = c["folder"]
    prompt = "/deepend:learn" + (f" {c['slug']}" if c.get("shared") else "")
    if new_window is None:
        new_window = _inside_claude() or not sys.stdin.isatty()
    if not new_window:
        if not shutil.which("claude"):
            raise SystemExit("Claude Code is not installed: the 'claude' command is missing.")
        os.chdir(folder)
        os.execvp("claude", ["claude", prompt])
    cmd = launch_command(folder, prompt)
    system = platform.system()
    try:
        if system == "Darwin":
            script = f'tell application "Terminal"\nactivate\ndo script "{cmd.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"\nend tell'
            subprocess.run(["osascript", "-e", script], check=True, capture_output=True, timeout=20)
        elif system == "Windows":
            subprocess.Popen(f'start "" cmd /k "cd /d "{folder}" && claude {prompt}"', shell=True)
        else:
            term = next((t for t in ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm") if shutil.which(t)), None)
            if not term:
                raise OSError("no terminal program found")
            subprocess.Popen([term, "-e", "bash", "-lc", cmd + "; exec bash"])
        return f"Opened a new terminal window: {c['title']} ({folder})"
    except Exception as e:
        return f"Could not open a new window ({e}). Run this in a terminal:\n  {cmd}"


def menu() -> None:
    """`deepend` with no command, in a terminal: pick a course, then Claude Code opens in its folder."""
    items = courses()
    print("Your deepend courses (most recent first):\n")
    print(table(items))
    if not items:
        return
    print("\nType a number and press Enter to start or resume learning (Enter = 1, q = quit): ", end="", flush=True)
    try:
        choice = input().strip() or "1"
    except EOFError:
        return
    if choice.lower() in ("q", "quit", "exit"):
        return
    print(open_course(find(choice, items)))


def new_course_folder(hint: str) -> Path:
    """A new, empty course folder in the library. The import renames it after the course title."""
    lib = library_dir()
    lib.mkdir(parents=True, exist_ok=True)
    if not (lib / LIBRARY_MARKER).exists() and not (lib / "courses").is_dir():
        write_text(lib / LIBRARY_MARKER, "deepend library: one folder for each course\n")
    d = lib / f".new-{slugify(hint, 30)}-{int(time.time())}"
    d.mkdir(parents=True)
    return d


def settle(folder: Path, slug: str) -> Path:
    """Give a new course folder its final name: the course name. Returns the folder."""
    folder = Path(folder)
    if not folder.name.startswith(".new-"):
        return folder
    target = folder.parent / slug
    n = 2
    while target.exists():
        target = folder.parent / f"{slug}-{n}"
        n += 1
    try:
        from . import watch
        info = watch._info(folder)
        if info.get("pid"):
            os.kill(int(info["pid"]), 15)   # the import page ends; the next job opens a page at the new place
    except Exception:
        pass
    folder.rename(target)
    return target


def split_legacy(src: Path | None = None) -> list[Path]:
    """Older deepend kept many courses in one folder (~/deepend). Move each course into its own folder in the
    library, with its builds and a copy of your notes and settings. Nothing is deleted."""
    src = Path(src or library_dir())
    made = []
    for slug in list_courses(src):
        target = library_dir() / slug
        if target.resolve() == src.resolve():
            continue
        target.mkdir(parents=True, exist_ok=True)
        if not (target / DATA).exists():
            shutil.move(str(src / "courses" / slug), str(target / DATA))
        if (src / "build" / slug).exists() and not (target / "projects").exists():
            shutil.move(str(src / "build" / slug), str(target / "projects"))
        for name in ("learner.md", "style.md", "notion-format.md", "config.json", "review.md", "progress.md"):
            if (src / name).exists() and not (target / name).exists():
                shutil.copy2(src / name, target / name)
        for d in ("kb", "tools"):
            if (src / d).is_dir() and not (target / d).exists():
                shutil.copytree(src / d, target / d)
        (target / "projects").mkdir(exist_ok=True)
        write_text(target / MARKER, "deepend workspace\nlayout: single\n")
        made.append(target)
    if made and src.resolve() == library_dir().resolve():
        write_text(src / LIBRARY_MARKER, "deepend library: one folder for each course\n")
    return made


def adopt(folder: Path) -> None:
    remember_place(Path(folder))


def install_shim() -> str:
    """Put a `deepend` command in ~/.local/bin, so `deepend` works in any terminal window."""
    py = Path(sys.executable)
    bindir = Path.home() / ".local" / "bin"
    bindir.mkdir(parents=True, exist_ok=True)
    if platform.system() == "Windows":
        shim = bindir / "deepend.cmd"
        write_text(shim, f'@echo off\r\nset DEEPEND_PLUGIN=1\r\n"{py}" -m deepend %*\r\n')
    else:
        shim = bindir / "deepend"
        write_text(shim, "#!/usr/bin/env bash\n"
                         "# deepend in any terminal: lists your courses and opens Claude Code in the one you pick.\n"
                         f'PY="{py}"\n'
                         'if [ ! -x "$PY" ]; then echo "deepend: open Claude Code once to finish the setup."; exit 1; fi\n'
                         'DEEPEND_PLUGIN=1 exec "$PY" -m deepend "$@"\n')
        shim.chmod(0o755)
    on_path = str(bindir) in os.environ.get("PATH", "").split(os.pathsep)
    msg = f"Installed {shim}."
    if not on_path:
        rc = "~/.zshrc" if platform.system() == "Darwin" else "~/.bashrc"
        msg += (f"\n{bindir} is not on your PATH yet. Add this line to {rc}, then open a new terminal:\n"
                f'  export PATH="$HOME/.local/bin:$PATH"')
    return msg
