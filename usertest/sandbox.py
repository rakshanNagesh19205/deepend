"""A private copy of one prepared course, with a fresh learner, for one test run.

The real library (~/deepend) and the real state (~/.deepend) are never touched.
The Python runtime of deepend is shared between runs (in ~/.deepend-usertest/runtime), so it is set up only once.
"""
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

HARNESS_HOME = Path(os.environ.get("USERTEST_HOME", Path.home() / ".deepend-usertest"))

# Files and folders in a course folder that belong to the learner, not to the prepared course.
LEARNER_FILES = {"progress.md", "review.md", "learner.md", ".status.json", ".watch.json", "notion_ids.json"}
LEARNER_DIRS = {"projects", "notion"}


@dataclass
class Sandbox:
    root: Path
    state: Path
    library: Path
    course: Path        # the course folder in the sandbox library
    anywhere: Path      # an unrelated folder: "a fresh Claude Code window"
    env: dict

    def cwd_for(self, start):
        return self.course if start == "course" else self.anywhere


def _ignore(src, names):
    src = Path(src)
    skip = set()
    for n in names:
        if n.endswith(".jsonl") or n in {"__pycache__", ".DS_Store"}:
            skip.add(n)
        # kb notes are the learner's, except the template
        if src.name == "kb" and n != "_template.md":
            skip.add(n)
    return skip


def is_legacy_course(src: Path) -> bool:
    """A course in the older layout: <workspace>/courses/<slug>/course.json."""
    return (src / "course.json").exists() and src.parent.name == "courses" and \
        (src.parent.parent / ".deepend-workspace").exists()


def copy_legacy_course(src: Path, dst: Path):
    """Make a one-course folder from an older many-course workspace. The source does not change."""
    ws = src.parent.parent
    dst.mkdir(parents=True)
    shutil.copytree(src, dst / ".deepend", ignore=_ignore)
    for name in ("style.md", "notion-format.md", "config.json"):
        if (ws / name).exists():
            shutil.copy2(ws / name, dst / name)
    if (ws / "tools").is_dir():
        shutil.copytree(ws / "tools", dst / "tools", ignore=_ignore)
    (dst / "kb").mkdir()
    if (ws / "kb" / "_template.md").exists():
        shutil.copy2(ws / "kb" / "_template.md", dst / "kb" / "_template.md")
    (dst / ".deepend-workspace").write_text("deepend workspace\nlayout: single\n")


def copy_course(src: Path, dst: Path):
    if is_legacy_course(src):
        copy_legacy_course(src, dst)
    elif not (src / ".deepend-workspace").exists():
        raise SystemExit(f"{src} is not a deepend course folder (no .deepend-workspace file).")
    elif not (src / ".deepend").is_dir():
        raise SystemExit(f"{src} holds many courses. Give one course: {src}/courses/<name>.")
    else:
        shutil.copytree(src, dst, ignore=_ignore, symlinks=False)
    for n in LEARNER_FILES:
        (dst / n).unlink(missing_ok=True)
    for n in LEARNER_DIRS:
        shutil.rmtree(dst / n, ignore_errors=True)
    (dst / "projects").mkdir()
    st = dst / ".deepend" / "state.json"
    st.write_text(json.dumps({"projects": {}, "events": []}, indent=2))
    (dst / "review.md").write_text("# Review\n\nNothing to review yet.\n")


def clean_path(path: str, first=None) -> str:
    """The tester's PATH without an active Python virtual environment: its own `deepend` would hide the plugin's."""
    venv = os.environ.get("VIRTUAL_ENV")
    parts = [p for p in path.split(os.pathsep)
             if p and not (venv and p.startswith(venv)) and "/.venv/" not in p + "/"]
    if first:
        parts = [str(first)] + [p for p in parts if p != str(first)]
    return os.pathsep.join(parts)


def make(base: Path, course_src: Path, persona, run_id: str, bin_first=None) -> Sandbox:
    root = base / run_id
    if root.exists():
        shutil.rmtree(root)
    state, library, anywhere = root / "state", root / "library", root / "anywhere"
    for p in (state, library, anywhere):
        p.mkdir(parents=True)
    course = library / course_src.name
    copy_course(course_src, course)
    (course / "learner.md").write_text(persona.learner_md)
    (state / "learner.md").write_text(persona.learner_md)

    runtime = HARNESS_HOME / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    (state / "runtime").symlink_to(runtime, target_is_directory=True)

    env = {k: v for k, v in os.environ.items()
           if k not in {"DEEPEND_HOME", "CLAUDE_PROJECT_DIR", "DEEPEND_START", "LANGWATCH_API_KEY",
                        "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SAFE_MODE", "VIRTUAL_ENV",
                        "ANTHROPIC_API_KEY"}}
    env["PATH"] = clean_path(os.environ.get("PATH", ""), bin_first)
    env.update({
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",   # no notes in the tester's real ~/.claude
        "DEEPEND_STATE": str(state),
        "DEEPEND_LIBRARY": str(library),
        "DEEPEND_NO_BROWSER": "1",
        "DEEPEND_NO_WATCH": "1",
        "DEEPEND_NOTIFY": "0",
    })
    return Sandbox(root=root, state=state, library=library, course=course, anywhere=anywhere, env=env)


def snapshot(sb: Sandbox, limit=60):
    """What the learner and the tutor left on disk, for the judge."""
    lines = []
    for p in sorted(sb.course.rglob("*")):
        rel = p.relative_to(sb.course)
        if rel.parts[0] in {".deepend", ".claude", "tools"} or p.is_dir():
            continue
        lines.append(f"{rel} ({p.stat().st_size} bytes)")
    events = []
    try:
        events = json.loads((sb.course / ".deepend" / "state.json").read_text()).get("events", [])
    except (OSError, ValueError):
        pass
    out = ["Files in the course folder:", *(lines[:limit] or ["(none)"])]
    out.append(f"Logged events: {len(events)}")
    for e in events[-15:]:
        out.append("- " + json.dumps(e, ensure_ascii=False)[:200])
    return "\n".join(out)
