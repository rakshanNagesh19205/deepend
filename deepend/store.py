"""File layout and JSON helpers.

A course folder (one course; made by /deepend:add in the library, default ~/deepend/<course>/):
  projects/<pid>/      where the learner builds each project
  kb/                  notes: one file per concept
  progress.md, review.md, learner.md, style.md, config.json
  .deepend/            the course data (course.json, lectures/, projects.json, state.json, exports, notion)

An older folder with many courses (pip install, `deepend init`) has this layout:
<home>/
  config.json          backend and model settings
  style.md             writing rules for every generated learner document
  CLAUDE.md, .claude/  the Claude Code learning workspace
  courses/<slug>/
    course.json        normalized course: chapters -> lectures -> segments
    lectures/<id>.json digest: corrected text, corrections, summary, concepts
    projects.json      project plan
    projects/<pid>/    spec.md, read.md, .solution.md, checks.json
    state.json         progress and event log
  kb/                  knowledge base: one file per mastered concept
  build/<slug>/<pid>/  where the learner builds each project (an older layout)
  review.md            review list (used when Notion is not connected)
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

DEFAULT_CONFIG = {
    "backend": "claude-cli",          # claude-cli | api | mock
    "profile": "pro",                 # pro | max  (see PROFILES)
    "max_words_per_digest_call": 6000,
    "max_words_per_spec_call": 30000,
}

# A profile sets how much of the Claude plan deepend uses. Keys in config.json override these.
PROFILES = {
    "pro": {                          # safe on Claude Pro; leaves most of the limit for your own work
        "models": {"fast": "sonnet", "smart": "sonnet"},
        "effort": {"fast": "medium", "smart": "medium"},
        "max_calls_per_run": "auto",  # sized from your pace and your current usage; or a number (0 = no cap)
        "jit_specs": True,            # write a project spec only when /learn reaches it
        "digest_mode": "patch",       # patch = model lists fixes only (cheap); full = model rewrites text
        "lectures_per_call": 6,
        "min_words": 60,              # lectures shorter than this get no model call
        "concurrency": 2,
    },
    "max": {
        "models": {"fast": "sonnet", "smart": "opus"},
        "effort": {"fast": "medium", "smart": "high"},
        "max_calls_per_run": 0,
        "jit_specs": False,
        "digest_mode": "full",
        "lectures_per_call": 1,
        "min_words": 30,
        "concurrency": 4,
    },
}

API_MODEL_IDS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}


MARKER = ".deepend-workspace"


LIBRARY_MARKER = ".deepend-library"


DATA = ".deepend"   # the course data inside a one-course folder


def is_workspace(p: Path) -> bool:
    """A course folder (deepend workspace): made by `deepend init` (marker file), or an older one
    (config.json and courses/). The library folder itself is not one."""
    p = Path(p)
    if (p / LIBRARY_MARKER).exists():
        return False
    return ((p / MARKER).exists() or (p / DATA / "course.json").exists()
            or ((p / "config.json").exists() and (p / "courses").is_dir()))


def is_single(root: Path) -> bool:
    """A one-course folder: the course data is in .deepend/, the builds in projects/."""
    root = Path(root)
    if (root / DATA / "course.json").exists():
        return True
    try:
        return "layout: single" in (root / MARKER).read_text(encoding="utf-8")
    except OSError:
        return False


def data_dir(root: Path) -> Path:
    """Where generated files go (exports, Notion pages): .deepend/ in a one-course folder."""
    return Path(root) / DATA if is_single(root) else Path(root)


def find_workspace(start: str | os.PathLike) -> Path | None:
    """The workspace that contains `start` (start itself or a parent folder), or None."""
    p = Path(start).expanduser().resolve()
    for d in (p, *p.parents):
        if is_workspace(d):
            return d
    return None


def home(path: str | os.PathLike | None = None) -> Path:
    """The workspace folder. --home and $DEEPEND_HOME name it exactly. Otherwise the folder where Claude Code
    (or the shell) runs: the course folder that contains it, or that folder itself."""
    given = path or os.environ.get("DEEPEND_HOME")
    if given:
        return Path(given).expanduser().resolve()
    start = Path(os.environ.get("DEEPEND_START") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    start = start.expanduser().resolve()
    return find_workspace(start) or start


def library_dir() -> Path:
    """The folder that holds one folder for each course. $DEEPEND_LIBRARY, else "library" in
    ~/.deepend/settings.json, else ~/deepend."""
    p = os.environ.get("DEEPEND_LIBRARY") or (read_json(state_dir() / "settings.json", {}) or {}).get("library")
    return Path(p or Path.home() / "deepend").expanduser()


def _places_file() -> Path:
    return state_dir() / "places.json"


def remember_place(folder: Path) -> None:
    """Remember a course folder outside the library, so `deepend courses` lists it too."""
    folder = Path(folder).resolve()
    try:
        if folder.parent == library_dir().resolve():
            return
    except OSError:
        pass
    places = read_json(_places_file(), []) or []
    if str(folder) not in places:
        write_json(_places_file(), places + [str(folder)])


def course_folders() -> list[Path]:
    """Every course folder on this computer that deepend knows: the library's subfolders, the library
    itself when it is an older multi-course workspace, and remembered places."""
    lib = library_dir()
    found: list[Path] = []
    if lib.is_dir():
        if is_workspace(lib):
            found.append(lib)
        found += sorted(d for d in lib.iterdir() if d.is_dir() and not d.name.startswith(".") and is_workspace(d))
    for p in read_json(_places_file(), []) or []:
        d = Path(p)
        if d.is_dir() and is_workspace(d) and d not in found:
            found.append(d)
    return found


def state_dir() -> Path:
    """Shared state for all workspaces on this computer (the deepend browser profile). $DEEPEND_STATE overrides."""
    p = Path(os.environ.get("DEEPEND_STATE") or Path.home() / ".deepend").expanduser()
    p.mkdir(parents=True, exist_ok=True)
    return p


def slugify(text: str, max_len: int = 60) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return (text[:max_len].rstrip("-")) or "course"


def read_json(path: Path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load_config(root: Path) -> dict:
    """Defaults <- profile <- config.json. Nested dicts (models, effort) merge key by key."""
    user = read_json(root / "config.json", {}) or {}
    profile = user.get("profile") or DEFAULT_CONFIG["profile"]
    if profile not in PROFILES:
        raise SystemExit(f"Unknown profile '{profile}' in config.json. Use: {', '.join(PROFILES)}")
    cfg = json.loads(json.dumps({**DEFAULT_CONFIG, **PROFILES[profile]}))
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    cfg["profile"] = profile
    return cfg


def course_dir(root: Path, slug: str) -> Path:
    return Path(root) / DATA if is_single(root) else Path(root) / "courses" / slug


def list_courses(root: Path) -> list[str]:
    if is_single(root):
        c = read_json(Path(root) / DATA / "course.json", None)
        return [c["slug"]] if c and c.get("slug") else []
    d = Path(root) / "courses"
    if not d.exists():
        return []
    return sorted(p.name for p in d.iterdir() if (p / "course.json").exists())


def resolve_course(root: Path, name: str | None) -> str:
    courses = list_courses(root)
    if not courses:
        raise SystemExit("No courses found. Run 'deepend ingest ...' first.")
    if not name:
        if len(courses) == 1:
            return courses[0]
        raise SystemExit(f"Name a course. Available: {', '.join(courses)}")
    if name in courses:
        return name
    matches = [c for c in courses if name.lower() in c]
    if len(matches) == 1:
        return matches[0]
    # the last part of the course URL (for example .../learn/introduction-to-ai) also works
    key = name.rstrip("/").rsplit("/", 1)[-1].lower()
    by_url = [c for c in courses
              if (read_json(course_dir(root, c) / "course.json", {}) or {}).get("url", "").rstrip("/").lower()
              .endswith("/" + key)]
    if len(by_url) == 1:
        return by_url[0]
    raise SystemExit(f"Course '{name}' not found. Available: {', '.join(courses)}")


def locate(name: str | None) -> tuple[Path, str] | None:
    """Find a course by name (or folder name, or number from `deepend courses`) in any course folder on this
    computer. Returns (course folder, course name)."""
    if not name:
        return None
    hits = []
    folders = course_folders()
    for folder in folders:
        for slug in list_courses(folder):
            title = ((read_json(course_dir(folder, slug) / "course.json", {}) or {}).get("title") or "").lower()
            key = str(name).lower()
            if key in (slug, folder.name.lower()) or key in slug or (len(key) > 3 and key in title):
                hits.append((folder, slug))
    exact = [h for h in hits if h[1] == name or h[0].name == name]
    if len(exact) == 1:
        return exact[0]
    return hits[0] if len(hits) == 1 else None


def iter_lectures(course: dict):
    for ch in course.get("chapters", []):
        for lec in ch.get("lectures", []):
            yield ch, lec


def load_state(root: Path, slug: str) -> dict:
    return read_json(course_dir(root, slug) / "state.json", {"projects": {}, "events": []})


def save_state(root: Path, slug: str, state: dict) -> None:
    if not is_workspace(root):
        # never make a stray courses/ folder in a folder that is not a course (the learner's progress would be lost)
        raise SystemExit(f"Not a deepend course folder: {root}. Progress was not saved.")
    write_json(course_dir(root, slug) / "state.json", state)


def now():
    """The current local time. DEEPEND_TIME_OFFSET_DAYS moves it forward, so a test can simulate 'the next day'."""
    import datetime as _dt
    import os as _os
    try:
        days = float(_os.environ.get("DEEPEND_TIME_OFFSET_DAYS") or 0)
    except ValueError:
        days = 0.0
    return _dt.datetime.now() + _dt.timedelta(days=days)


def today() -> str:
    return now().strftime("%Y-%m-%d")


def log_event(root: Path, slug: str, project_id: str | None, kind: str, detail: str = "") -> dict:
    state = load_state(root, slug)
    ev = {"t": now().strftime("%Y-%m-%dT%H:%M:%S"), "project": project_id, "kind": kind, "detail": detail}
    state.setdefault("events", []).append(ev)
    save_state(root, slug, state)
    return ev
