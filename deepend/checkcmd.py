"""Review the shell commands in a project's checks before `deepend check` runs them.

A model writes these commands from course text (captions or web pages). Claude Code asks permission only for
the outer `deepend check` call, so deepend itself must decide which commands are safe to run.

- safe:  every part uses a known test program (pytest, python <file>, node <file>, grep, ...) inside the
         project folder, with no network, no deleting, and no inline code. It runs.
- ask:   anything else. It does not run until the learner sees the exact command and says yes. The yes is saved
         for that exact command text; a changed command needs a new yes.
"""
from __future__ import annotations

import hashlib
import re
import shlex
from pathlib import Path

from .store import read_json, write_json

# program -> allowed first arguments (None: any arguments, still checked below)
SAFE = {
    "pytest": None, "python": None, "python3": None, "node": None, "grep": None, "egrep": None, "fgrep": None,
    "test": None, "[": None, "cat": None, "head": None, "tail": None, "wc": None, "ls": None, "diff": None,
    "cmp": None, "jq": None, "echo": None, "true": None, "false": None, "sort": None, "uniq": None, "find": None,
    "npm": {"test", "run", "t"}, "go": {"test", "vet", "build", "run"}, "cargo": {"test", "check", "build", "run"},
    "java": None, "javac": None, "tsc": None, "ruby": None,
}
NETWORK = {"curl", "wget", "pip", "pip3", "npx", "uvx", "git", "ssh", "scp", "nc", "ncat", "telnet", "ftp",
           "rsync", "docker", "brew", "apt", "apt-get", "yarn", "pnpm", "http", "https"}
DELETE = {"rm", "rmdir", "unlink", "mv", "shred", "truncate", "dd"}
POWER = {"sudo", "su", "chmod", "chown", "eval", "exec", "source", ".", "sh", "bash", "zsh", "env", "xargs",
         "osascript", "open", "kill", "pkill", "crontab", "launchctl", "systemctl"}
INLINE = {"python": {"-c"}, "python3": {"-c"}, "node": {"-e", "--eval", "-p", "--print"}, "ruby": {"-e"}}
PY_MODULES = {"pytest", "unittest", "doctest", "py_compile", "compileall", "json.tool", "mypy", "ruff", "pyflakes"}
FIND_BAD = {"-delete", "-exec", "-execdir", "-ok", "-fprint", "-fprintf"}
SPLIT = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")


def _reasons_for(part: str) -> list[str]:
    try:
        words = shlex.split(part)
    except ValueError:
        return ["the command cannot be read"]
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):     # VAR=value before the program
        words = words[1:]
    if not words:
        return []
    prog = Path(words[0]).name
    args = words[1:]
    out = []
    if prog in NETWORK:
        out.append("uses the network or installs software")
    elif prog in DELETE:
        out.append("deletes or moves files")
    elif prog in POWER:
        out.append("runs other commands or changes permissions")
    elif prog not in SAFE:
        out.append(f"uses a program that deepend does not check ({prog})")
    else:
        first = SAFE[prog]
        if first is not None and (not args or args[0] not in first):
            out.append(f"runs '{prog} {args[0] if args else ''}', not a test")
        if INLINE.get(prog, set()) & set(args):
            out.append("runs code that is written in the command itself")
        if prog == "find" and FIND_BAD & set(args):
            out.append("find can delete files or run commands")
        if prog in ("python", "python3") and "-m" in args:
            mod = args[args.index("-m") + 1] if args.index("-m") + 1 < len(args) else ""
            if mod not in PY_MODULES:
                out.append(f"runs the Python module '{mod}', not a test")
    if words[0].startswith(("/", "~")) and prog not in SAFE:
        out.append("runs a program from outside the project folder")
    for a in args:
        if a.startswith(("~", "$HOME", "${HOME}")) or a == ".." or a.startswith("../") or "/../" in a or \
                (a.startswith("/") and a != "/dev/null" and not a.startswith("/dev/std")):
            out.append("reads or writes outside the project folder")
            break
    return out


def review(cmd: str) -> list[str]:
    """Why a command needs the learner's yes. An empty list: safe to run."""
    reasons: list[str] = []
    if re.search(r"\$\(|`|<\(|>\(", cmd):
        reasons.append("runs a command inside the command")
    redirect = [m for m in re.findall(r"\d*>>?\s*&?\S*", cmd) if not re.fullmatch(r"\d*>&\d|\d*>>?\s*/dev/null", m)]
    if redirect:
        reasons.append("writes to a file")
    for part in SPLIT.split(cmd.strip()):
        for r in _reasons_for(re.sub(r"\d*>>?\s*&?\S*", "", part)):
            if r not in reasons:
                reasons.append(r)
    return reasons


def digest(cmd: str) -> str:
    return hashlib.sha256(cmd.encode()).hexdigest()[:16]


def approvals_file(project_dir: Path) -> Path:
    return project_dir / "approved-commands.json"


def approved(project_dir: Path, cmd: str) -> bool:
    return digest(cmd) in read_json(approvals_file(project_dir), {})


def approve(project_dir: Path, cmd: str) -> None:
    data = read_json(approvals_file(project_dir), {})
    data[digest(cmd)] = cmd
    write_json(approvals_file(project_dir), data)
