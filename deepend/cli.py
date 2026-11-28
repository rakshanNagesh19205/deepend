"""deepend command line."""
from __future__ import annotations

import argparse
import json
import re
import os
import shutil
import sys
import urllib.parse
from pathlib import Path

from . import index as idx
from . import pipeline
from .ingest import local as ing_local
from . import sites as _sites
from .ingest import save_course, stats
from .ingest import youtube as ing_youtube
from .store import (DEFAULT_CONFIG, course_dir, home, iter_lectures, list_courses, load_state,
                    read_json, resolve_course, write_json, write_text)

TEMPLATE = Path(__file__).parent / "template"
USER_FILES = {"style.md", "learner.md"}  # never overwritten, not even with --force (nor anything in tools/)


def _plugin_mode() -> bool:
    """True when deepend runs from the Claude Code plugin: its bin/deepend launcher sets DEEPEND_PLUGIN=1, and
    its Python environment is ~/.deepend/runtime (so a direct call of that Python counts too)."""
    if os.environ.get("DEEPEND_PLUGIN") == "1" or os.environ.get("CLAUDE_PLUGIN_ROOT"):
        return True
    from .store import state_dir
    try:
        return Path(sys.prefix).resolve().is_relative_to((state_dir() / "runtime").resolve())
    except OSError:
        return False


def tutor_rules() -> str:
    """The tutor rules: the body of the tutor skill, without its frontmatter."""
    text = (TEMPLATE / "skills" / "tutor" / "SKILL.md").read_text(encoding="utf-8")
    return text.split("---\n", 2)[2].lstrip() if text.startswith("---") else text


GITIGNORE = """
# deepend: course content is for your personal study only. Keep it out of git.
.deepend/
courses/
notion/
lessons/
.status.json
.watch.json
.usage*.json
.usage*.jsonl
"""


def _git_root(p: Path) -> Path | None:
    for d in (p, *p.parents):
        if (d / ".git").exists():
            return d
    return None


def cmd_init(args) -> None:
    from .store import MARKER, is_single
    root = home(args.home)
    root.mkdir(parents=True, exist_ok=True)
    plugin = _plugin_mode()
    for src in TEMPLATE.rglob("*"):
        if src.is_dir():
            continue
        rel = src.relative_to(TEMPLATE)
        if rel.parts[0] == "skills":
            continue  # the plugin loads the skill; CLAUDE.md is written below in the other mode
        if plugin and rel.parts[0] == ".claude":
            continue  # the plugin brings the commands; settings are written below
        dst = root / rel
        if dst.exists() and (not args.force or str(rel) in USER_FILES or rel.parts[0] == "tools"):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    layout = getattr(args, "layout", None)
    if layout is None:   # the plugin makes one-course folders; an older folder with courses keeps its layout
        has_old = (root / "courses").is_dir() and any((root / "courses").iterdir())
        layout = "single" if plugin and not has_old else ("single" if is_single(root) else "multi")
    for d in (("kb", "projects") if layout == "single" else ("courses", "kb", "build")):
        (root / d).mkdir(exist_ok=True)
    from .store import state_dir
    shared = state_dir() / "learner.md"   # the learner's details, shared by all course folders
    mine = root / "learner.md"
    if shared.exists() and mine.exists() and mine.read_bytes() == (TEMPLATE / "learner.md").read_bytes():
        shutil.copy2(shared, mine)
    (root / MARKER).write_text("deepend workspace\n" + ("layout: single\n" if layout == "single" else ""),
                               encoding="utf-8")
    if not (root / "config.json").exists():
        write_json(root / "config.json", {"backend": DEFAULT_CONFIG["backend"]})
    if not (root / "review.md").exists():
        write_text(root / "review.md", "# Review list\n\nItems to go through again. Newest at the bottom.\n\n")
    claude_md = root / "CLAUDE.md"
    ours = claude_md.exists() and claude_md.read_text(encoding="utf-8").startswith("# deepend tutor")
    if plugin and ours:
        claude_md.unlink()   # the plugin's tutor skill replaces it
    elif not plugin and (not claude_md.exists() or (ours and args.force)):
        write_text(claude_md, tutor_rules())
    elif not plugin and not ours:
        print("Note: this folder has its own CLAUDE.md, so deepend did not write its tutor rules there. "
              "Install the deepend plugin, or add this line to CLAUDE.md: @" + str(TEMPLATE / "skills" / "tutor" / "SKILL.md"))
    settings_path = root / ".claude" / "settings.json"
    settings = read_json(settings_path, {}) or {}
    current = (settings.get("statusLine") or {}).get("command", "")
    if not current or "deepend" in current:
        settings["statusLine"] = {"type": "command", "command": _statusline_cmd(root), "refreshInterval": 2}
    hooks = settings.setdefault("hooks", {})
    starts = [h for h in hooks.get("SessionStart", []) if "deepend" not in json.dumps(h)]
    if not plugin:
        brief_cmd = f'"{sys.executable}" -m deepend --home "{root}" brief'
        starts.append({"hooks": [{"type": "command", "command": brief_cmd}]})
    if starts:
        hooks["SessionStart"] = starts
    else:
        hooks.pop("SessionStart", None)
    if not hooks:
        settings.pop("hooks", None)
    if plugin:   # the plugin brings the MCP server; drop the project copy so nothing runs twice
        settings["enabledMcpjsonServers"] = [x for x in settings.get("enabledMcpjsonServers", []) if x != "deepend"]
        if not settings["enabledMcpjsonServers"]:
            settings.pop("enabledMcpjsonServers")
        perms = settings.get("permissions", {})
        if "allow" in perms:
            perms["allow"] = [x for x in perms["allow"] if x != "mcp__deepend"]
    write_json(settings_path, settings)
    # commands moved to the /deepend: namespace; remove old top-level copies that deepend made
    for old in ("learn", "stuck", "check", "quiz", "chaos", "gap", "done", "progress", "sync"):
        f = root / ".claude" / "commands" / f"{old}.md"
        if f.exists() and ("mcp__deepend" in f.read_text(encoding="utf-8") or "deepend" in f.read_text(encoding="utf-8")):
            f.unlink()
    old_pet = root / ".claude" / "commands" / "deepend" / "pet.md"   # the pet was removed in 0.5
    if old_pet.exists():
        old_pet.unlink()
    mcp_path = root / ".mcp.json"
    if plugin:
        cmd_dir = root / ".claude" / "commands" / "deepend"
        for f in list(cmd_dir.glob("*.md")) if cmd_dir.exists() else []:
            if (TEMPLATE / ".claude" / "commands" / "deepend" / f.name).exists():
                f.unlink()   # the plugin brings /deepend: commands; project copies would show twice
        if cmd_dir.exists() and not any(cmd_dir.iterdir()):
            cmd_dir.rmdir()
        if mcp_path.exists():
            mcp = read_json(mcp_path, {}) or {}
            (mcp.get("mcpServers") or {}).pop("deepend", None)
            if mcp.get("mcpServers"):
                write_json(mcp_path, mcp)
            else:
                mcp_path.unlink()
    else:
        mcp = {"mcpServers": {"deepend": {"command": sys.executable,
                                          "args": ["-m", "deepend", "--home", str(root), "mcp"]}}}
        write_json(mcp_path, mcp)
    repo = _git_root(root)
    if repo:
        gi = root / ".gitignore"
        text = gi.read_text(encoding="utf-8") if gi.exists() else ""
        if "# deepend:" not in text:
            write_text(gi, text.rstrip("\n") + ("\n" if text else "") + GITIGNORE.lstrip("\n"))
    from .store import remember_place
    remember_place(root)
    if getattr(args, "quiet", False):
        return
    courses = list_courses(root)
    if courses:
        print(f"Workspace updated: {root}. Your {len(courses)} course(s), notes, and learner.md are unchanged.\n"
              f"Next: start a new Claude Code session in {root}, then type /deepend:learn or /deepend:add.")
    else:
        print(f"Workspace ready: {root}\n"
              f"Next: in Claude Code in this folder, type /deepend:add and paste a course link.")
    if repo:
        print(f"This folder is in a git repository ({repo}). Course files are listed in .gitignore.")


def cmd_project_dir(args) -> None:
    from .tools import build_dir
    root = home(args.home)
    d = build_dir(root, resolve_course(root, args.course), args.project)
    d.mkdir(parents=True, exist_ok=True)
    print(d)


def cmd_courses(args) -> None:
    from . import library
    print(library.table(library.courses()))


def cmd_open(args) -> None:
    from . import library
    print(library.open_course(library.find(args.name), new_window=True if args.new_window else None))


def cmd_library(args) -> None:
    from . import library
    from .store import library_dir
    if args.action == "where":
        print(library_dir())
    elif args.action == "adopt":
        library.adopt(Path(args.path or home()))
        print(library.table(library.courses()))
    else:
        made = library.split_legacy(Path(args.path) if args.path else None)
        for m in made:
            cmd_init(argparse.Namespace(home=str(m), force=False, quiet=True))
        print("\n".join(f"Course folder: {m}" for m in made) or "Nothing to split: each course already has its own folder.")


def cmd_install_shim(args) -> None:
    from . import library
    print(library.install_shim())


def cmd_watch(args) -> None:
    from . import watch
    root = home(args.home)
    if args.serve:
        return watch.serve(root)
    u = watch.ensure(root)
    print(f"Progress page: {u}" if u else "Could not start the progress page. The status line still works.")


def cmd_events(args) -> None:
    from . import status
    try:
        status.events(args.home, follow=args.follow, interval=args.interval)
    except KeyboardInterrupt:
        pass


def cmd_where(args) -> None:
    from .store import find_workspace, locate
    if getattr(args, "name", None):
        hit = locate(args.name)
        print(hit[0] if hit else "none")
        return
    ws = find_workspace(args.home) if args.home else find_workspace(home())
    print(ws if ws else "none")


def _course_root(args) -> tuple[Path, bool]:
    """Where a new course goes. --home or $DEEPEND_HOME: that folder. A course folder without a course yet:
    that folder. Otherwise a new folder in the library (default ~/deepend), named after the course."""
    from .store import is_workspace
    if args.home or os.environ.get("DEEPEND_HOME"):
        root = home(args.home)
        if not is_workspace(root):
            cmd_init(argparse.Namespace(home=str(root), force=False, quiet=True))
        return root, False
    root = home()
    if is_workspace(root) and not list_courses(root):
        return root, False
    from . import library
    folder = library.new_course_folder(_hint(getattr(args, "source", "") or "course"))
    cmd_init(argparse.Namespace(home=str(folder), force=False, quiet=True, layout="single"))
    return folder, True


SITES = _sites.available()


def _hint(src: str) -> str:
    src = src.rstrip("/")
    for pat in (r"/course/([^/?#]+)", r"/learn/([^/?#]+)", r"/courses/([^/?#]+)", r"course-v1:([^/?#]+)"):
        m = re.search(pat, src)
        if m:
            return m.group(1)
    if src.startswith("http"):
        parts = [x for x in src.split("://", 1)[-1].split("/") if x and not x.startswith(("#", "?"))]
        return (parts[-1] if len(parts) > 1 else parts[0].split(".")[-2] if parts and "." in parts[0] else "course")
    return Path(src).stem


def _settle(root: Path, slug: str, new: bool) -> Path:
    if not new:
        return root
    from . import library
    root = library.settle(root, slug)
    print(f"Course folder: {root}\n"
          f"Add --home \"{root}\" to the next deepend commands for this course, or open it with: deepend open {slug}")
    return root


def _ingest(args, root: Path) -> str:
    from . import sites
    src = args.source
    kind = getattr(args, "kind", None) or _detect(src)
    if False:
        pass
    elif kind == "youtube":
        course = ing_youtube.ingest(src, lang=args.lang, split_chapters=args.split_chapters, title=args.title)
    elif kind in ("pages", "topic"):
        course = _read_pages(args, src, kind)
    else:
        course = ing_local.ingest(src, title=args.title)
    if args.title:
        course["title"] = args.title
    slug = save_course(root, course, args.slug)
    s = stats(course)
    print(f"Ingested '{course['title']}' as {slug}: {s['lectures']} lectures in {s['chapters']} chapters, "
          f"{s['lectures_with_text']} with text, {s['words']:,} words ({s['auto_captioned']} auto-captioned).")
    for line in _access_lines(course) + _source_lines(course):
        print(line)
    if s["lectures_with_text"] == 0:
        print("Warning: no lecture has text. Check the caption language (--lang) or the export.")
    return slug


def _read_pages(args, src: str, kind: str) -> dict:
    """Free public pages, one or more sources (topic mode: the picked sources)."""
    from .ingest import pages as ing_pages
    labels: dict = {}
    if kind == "topic":
        from . import topic as tp
        urls, labels = tp.picked(src, args.pick or "")
        title = args.title or f"{src.strip().title()} (free sources)"
    else:
        urls, title = [src] + list(getattr(args, "also", None) or []), args.title
    video = lambda u: ing_youtube.ingest(u, lang=args.lang, split_chapters=args.split_chapters)  # noqa: E731
    course = ing_pages.ingest(urls, title=title, max_pages=int(getattr(args, "max_pages", 0) or ing_pages.MAX_PAGES),
                              prefix=getattr(args, "link_prefix", None), video=video, labels=labels,
                              focus_words=re.findall(r"[a-z0-9]+", src.lower()) if kind == "topic" else None)
    if kind == "topic":
        course["topic"] = src
    return course


def _source_lines(course: dict) -> list[str]:
    out = []
    for s in course.get("sources") or []:
        if s["kind"] == "list":
            out.append(f"List page (not a lesson): {s['url']}. Its links can be sources: "
                       f"deepend topic \"<topic>\" finds and checks them.")
        elif s["kind"] == "failed":
            out.append(f"Could not read: {s['url']}")
        else:
            more = f" ({s['left_out']} more pages left out by the page limit)" if s.get("left_out") else ""
            out.append(f"Source: {s['title']}: {s['lessons']} lessons{more}")
    if course.get("reader"):
        out.append(course["reader"])
    return out


def cmd_topic(args) -> None:
    from . import topic as tp
    if not args.pick:
        for line in tp.report(tp.find(args.topic)):
            print(line)
        return
    args.source, args.kind = args.topic, "topic"
    cmd_add(args)


def cmd_key(args) -> None:
    from . import keys
    if args.remove:
        print("Removed the Firecrawl key." if keys.remove(args.service) else "No Firecrawl key was saved.")
        return
    if args.status:
        where = keys.source(args.service)
        print({"env": "Firecrawl key: set (from FIRECRAWL_API_KEY)", "file": "Firecrawl key: set",
               "": "Firecrawl key: not set (deepend uses the free service with no key)"}[where])
        return
    from . import keypage
    keypage.run(args.service, open_browser=not args.no_browser, timeout=args.timeout)


def _imported(root: Path, slug: str) -> None:
    """End the status line job after an import without prepare, so it does not stay 'running'."""
    from . import status
    status.finish(root, "import", True, f"{slug} imported ✓ next: choose a pace", notify_cfg=False)
    print(f"Next: deepend --home \"{root}\" estimate {slug}")


def _access_lines(course: dict) -> list[str]:
    a = course.get("access") or {}
    if not a:
        return []
    out = []
    if a.get("known"):
        out.append(f"Access: {a['lessons'] - a['locked']} open, {a['locked']} locked for your account"
                   + (" (not imported)" if a["locked"] else "") + ".")
        if a.get("locked_missing"):
            out.append("Locked: " + "; ".join(a["locked_missing"][:8])
                       + (" ..." if len(a["locked_missing"]) > 8 else ""))
    no_text = [t for t in a.get("no_text") or [] if t not in (a.get("locked_missing") or [])]
    if no_text:
        out.append(f"No text ({len(no_text)}): " + "; ".join(no_text[:8]) + (" ..." if len(no_text) > 8 else ""))
    if a.get("skipped"):
        out.append("Not imported (videos and readings only): "
                   + ", ".join(f"{n} {k}" for k, n in sorted(a["skipped"].items())) + ".")
    return out




def _on_site(src: str, domains: tuple[str, ...]) -> bool:
    """True if the link's host is one of the domains or a subdomain of one. It checks the host only, so
    'https://example.com/?youtube.com' and 'https://notyoutube.com' do not match 'youtube.com'."""
    host = (urllib.parse.urlsplit(src).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def _detect(src: str) -> str:
    if src.startswith(("http://", "https://")) and _on_site(src, ("youtube.com", "youtu.be")):
        return "youtube"
    p = Path(src).expanduser()
    if p.is_dir() or p.suffix.lower() == ".zip":
        return "folder"
    if src.startswith("http"):
        if _on_site(src, ("vimeo.com", "dailymotion.com", "twitch.tv")):
            return "youtube"  # video sites: yt-dlp
        return "pages"        # free public pages (docs, tutorials): Firecrawl, then MarkItDown
    raise SystemExit(f"Cannot tell what '{src}' is. Give a link, a folder, or a .zip file "
                     "(deepend ingest --help lists the kinds).")


def cmd_ingest(args) -> None:
    root, new = _course_root(args)
    _settle(root, _ingest(args, root), new)


def _stopped(reason: str, slug: str, root: Path | None = None) -> None:
    from . import status
    if root:
        status.finish(root, "prepare", False, f"stopped ({reason[:60]}); run: deepend prepare {slug}")
    print(f"\nStopped: {reason}")
    if "max_calls_per_run" in reason:
        print("    This leaves the rest of your Claude limit for your own work.")
    print(f"    Run again later to continue: deepend prepare {slug}")


def _prepare(root: Path, slug: str, args) -> None:
    from .llm import StopRun
    from .store import load_config
    cfg = load_config(root)
    steps = args.steps.split(",") if args.steps else ["digest", "plan", "modules", "specs", "index"]
    if cfg.get("jit_specs") and not args.steps:
        steps = [s for s in steps if s != "specs"]
    budget = pipeline.run_config(root, slug).get("max_calls_per_run")
    pace = (read_json(course_dir(root, slug) / "pace.json", {}) or {}).get("pace", "miserly")
    print(f"Profile: {cfg['profile']} · pace {pace} · this run: up to {budget or 'unlimited'} model calls "
          f"(Sonnet, {cfg['effort'].get('fast', 'medium')} effort)")
    try:
        if "digest" in steps:
            print("1/4 Correcting transcripts and extracting concepts...")
            r = pipeline.digest(root, slug, force=args.force, repo=args.repo)
            print(f"    done {r['done']}, cached {r['cached']}, empty {r['empty']}, failed {r['failed']}, "
                  f"left {r['remaining']}, model calls {r['calls']}")
            pipeline.corrections_report(root, slug)
            if r["failed"]:
                print(f"    Failures are in {course_dir(root, slug) / 'digest_failures.txt'}.")
            if r["stopped"]:
                return _stopped(r["stopped"], slug, root)
            if r["remaining"]:
                return _stopped(f"{r['remaining']} lectures are not done yet", slug, root)
        if "plan" in steps:
            print("2/4 Planning projects...")
            from . import status
            status.update(root, "prepare", "planning projects (1 model call)")
            plan = pipeline.plan(root, slug, force=args.force)
            print(f"    {len(plan['projects'])} projects. Test-out candidates: {', '.join(plan['skipped_known']) or 'none'}")
        if "modules" in steps:
            from . import modules as mod, status
            print("2b/4 Planning modules, practice modes, and free tools...")
            status.update(root, "prepare", "planning modules (1 model call)")
            m = mod.build(root, slug, force=args.force)
            print(f"    {len(m['modules'])} modules, about {m['plan_hours']} hours (the course has "
                  f"{m['video_hours']} hours of video)")
        if "specs" in steps:
            print("3/4 Writing project specs, reading chapters, and tutor notes...")
            r = pipeline.specs(root, slug, force=args.force)
            print(f"    done {r['done']}, cached {r['cached']}, failed {r['failed']}")
            for f in r["failures"]:
                print("    " + f)
            if r["stopped"]:
                return _stopped(r["stopped"], slug, root)
        elif cfg.get("jit_specs"):
            print("3/4 Specs: written one at a time, when /learn reaches each project (profile setting).")
        if "index" in steps:
            print("4/4 Building the search index...")
            from . import status
            status.update(root, "prepare", "building the search index")
            print(f"    {idx.build(root, slug)} chunks indexed")
    except StopRun as e:
        return _stopped(str(e), slug, root)
    from . import status
    status.finish(root, "prepare", True, f"ready ✓ type /deepend:learn {slug}")
    print(f"\nReady. Open Claude Code in {root} and type: /deepend:learn {slug}")


def cmd_modules(args) -> None:
    """Plan the modules of a course (one model call), or show the plan."""
    from . import modules as mod
    root = home(args.home)
    slug = resolve_course(root, args.course)
    if args.show:
        print(mod.plan_json(root, slug) or f"No module plan yet. Run: deepend modules {slug}")
        return
    from . import status
    status.update(root, "modules", "planning modules (1 model call)")
    m = mod.build(root, slug, force=args.force or args.listed_hours is not None, listed_hours=args.listed_hours)
    status.finish(root, "modules", True, f"{len(m['modules'])} modules ready ✓", notify_cfg=False)
    print(f"{len(m['modules'])} modules, about {m['plan_hours']} hours (video: {m['video_hours']} hours).")


def cmd_lesson(args) -> None:
    """The reading page of a module. The first time: one model call. After that: no tokens."""
    from . import lessons, status
    root = home(args.home)
    slug = resolve_course(root, args.course)
    if args.all:
        plan = read_json(course_dir(root, slug) / "modules.json", None) or {"modules": []}
        ids = [m["id"] for m in plan["modules"]]
    else:
        ids = [args.module]
    r = {}
    for n, mid in enumerate(ids, 1):
        status.update(root, "lesson", "writing the reading page (1 model call)", n - 1, len(ids))
        r = lessons.build(root, slug, mid, force=args.force)
        status.update(root, "lesson", "writing the reading page", n, len(ids))
    status.finish(root, "lesson", True, "reading page ready ✓", notify_cfg=False)
    if not r:
        raise SystemExit(f"No module plan for {slug} yet. Run: deepend modules {slug}")
    print(f"Reading page: {r['page']}")
    print(f"{r['title']}: about {r['read_minutes']} minutes to read." + ("" if r["made"] else " (No new model call.)"))
    if len(ids) == 1 and not args.no_open and os.environ.get("DEEPEND_NO_BROWSER") != "1":
        import webbrowser
        webbrowser.open(Path(r["page"]).resolve().as_uri())


def cmd_learner(args) -> None:
    """The learner model of a course in plain words: mastery, pace, engagement, time left. No tokens."""
    from . import learner
    root = home(args.home)
    print(learner.report(root, resolve_course(root, args.course)))


def cmd_overview(args) -> None:
    """The course overview: modules, projects, capstones, time, and tools with their free path. No tokens."""
    from . import modules as mod
    root = home(args.home)
    slug = resolve_course(root, args.course)
    print(mod.overview(root, slug) or f"No module plan yet. Run: deepend modules {slug} (one model call).")


def cmd_spec(args) -> None:
    """Write the spec for one project now (used by /learn when specs are written just in time)."""
    root = home(args.home)
    slug = resolve_course(root, args.course)
    from . import status
    r = pipeline.specs(root, slug, force=args.force, only=[args.project])
    status.finish(root, "spec", not (r.get("stopped") or r["failed"]),
                  f"{args.project} {'ready ✓' if r['done'] or r['cached'] else 'not written'}", notify_cfg=False)
    if r.get("stopped"):
        raise SystemExit(f"Stopped: {r['stopped']}. Run again after the limit resets.")
    if r["failed"]:
        raise SystemExit("Spec failed: " + "; ".join(r["failures"]))
    print(f"{args.project}: spec {'written' if r['done'] else 'already exists'}")


def cmd_prepare(args) -> None:
    root = home(args.home)
    _prepare(root, resolve_course(root, args.course), args)


def cmd_add(args) -> None:
    root, new = _course_root(args)
    slug = _ingest(args, root)
    root = _settle(root, slug, new)
    if getattr(args, "no_prepare", False):
        _imported(root, slug)
        return
    _prepare(root, slug, args)


def cmd_status(args) -> None:
    root = home(args.home)
    slugs = [resolve_course(root, args.course)] if args.course else list_courses(root)
    if not slugs:
        from . import library
        print(library.table(library.courses()))
        return
    for slug in slugs:
        c = read_json(course_dir(root, slug) / "course.json")
        n_lec = sum(1 for _ in iter_lectures(c))
        n_dig = len(list((course_dir(root, slug) / "lectures").glob("L*.json")))
        pl = read_json(course_dir(root, slug) / "projects.json", {"projects": []})
        st = load_state(root, slug)["projects"]
        print(f"\n{slug} — {c['title']} [{c['source']}]")
        print(f"  digested {n_dig}/{n_lec} lectures | projects {len(pl['projects'])} | "
              f"index {'yes' if (course_dir(root, slug) / 'index.json').exists() else 'no'}")
        for line in _access_lines(c):
            print("  " + line)
        for p in pl["projects"]:
            s = st.get(p["id"], {}).get("status", "not_started")
            mark = {"done": "x", "skipped": "-"}.get(s, " ")
            print(f"  [{mark}] {p['id']} {p['title']} ({s})")


def cmd_search(args) -> None:
    root = home(args.home)
    slug = resolve_course(root, args.course) if args.course else None
    for h in idx.search(root, args.query, slug, args.k):
        print(f"\n{h['course']} {h['lecture']} @ {h['at']} — {h['title']}\n  {h['link']}\n  {h['text'][:300]}...")


def cmd_check(args) -> None:
    from . import tools
    root = home(args.home)
    approve = [x.strip() for x in (args.approve or "").split(",") if x.strip()]
    r = tools.check(root, resolve_course(root, args.course), args.project, timeout=args.timeout, approve=approve)
    for x in r["results"]:
        mark = x["result"]
        print(f"{mark:5} {x['id']}  {x.get('what', '')}" + (f"  [{x.get('how')}]" if mark == "TUTOR" else ""))
        if x["result"] == "FAIL" and x.get("tail"):
            print("      " + x["tail"].strip().replace("\n", "\n      ")[-800:])
        if mark == "ASK":
            print(f"      command: {x['command']}")
            print(f"      not run: it {'; it '.join(x['why'])}.")
    if r["ask"]:
        print(f"Not run yet: {', '.join(r['ask'])}. Show each command to the learner. Run them only after a yes: "
              f"deepend check {args.course} {args.project} --approve {','.join(r['ask'])}")
    if r["failed"]:
        raise SystemExit(1)


def cmd_chaos(args) -> None:
    from . import tools
    root = home(args.home)
    print(tools.chaos(root, resolve_course(root, args.course), args.project))


def cmd_kb(args) -> None:
    from . import tools
    root = home(args.home)
    if args.action == "due":
        print(json.dumps(tools.kb_due(root, limit=args.limit), indent=1, ensure_ascii=False))
        return
    if not args.concept:
        raise SystemExit(f"deepend kb {args.action}: name the concept.")
    if args.action == "result":
        if args.correct == args.wrong:
            raise SystemExit("deepend kb result: give --correct or --wrong.")
        print(json.dumps(tools.kb_result(root, args.concept, correct=args.correct), ensure_ascii=False))
        return
    if args.course and args.project:   # a note during a project is also a sign of work, for the resume
        from .store import is_workspace, log_event, resolve_course
        if is_workspace(root):
            try:
                log_event(root, resolve_course(root, args.course), args.project, "note", args.concept)
            except SystemExit:
                pass
    path = tools.kb_add(root, args.concept, course=args.course or "", project=args.project or "",
                        failure=args.failure or "", my_words=args.my_words or "", when=args.when or "",
                        used=args.used or "", source=args.source or "", status=args.status or "",
                        quiz_score=args.quiz or "")
    print(path)


def cmd_publish(args) -> None:
    from . import tools
    root = home(args.home)
    print(tools.publish(root, resolve_course(root, args.course), args.project, public=args.public,
                        dry_run=args.dry_run))


def cmd_notion(args) -> None:
    from . import tools
    root = home(args.home)
    if args.action == "render":
        r = tools.notion_render(root, only_changed=not args.all,
                                lessons=[x for x in (args.lesson or "").split(",") if x])
        print(json.dumps(r, indent=1, ensure_ascii=False))
    elif args.action == "set-id":
        tools.set_notion_id(root, args.key, args.value)
        print(f"{args.key} = {args.value}")
    elif args.action == "mark-synced":
        print(f"{tools.notion_mark_synced(root, args.key.split(',') if args.key else None)} pages marked synced")
    if args.action in ("set-id", "mark-synced"):   # the reading pages get the Notion buttons and links
        from . import lessons
        from .store import list_courses
        for slug in list_courses(root):
            try:
                lessons.refresh(root, slug)
            except Exception:
                pass


def _statusline_cmd(root: Path) -> str:
    return f'"{sys.executable}" -m deepend --home "{root}" statusline'


def cmd_estimate(args) -> None:
    from . import usage
    from .store import load_config
    root = home(args.home)
    slug = resolve_course(root, args.course)
    cfg = load_config(root)
    r = usage.options(root, slug, cfg)
    if args.json:
        print(json.dumps(r, indent=1))
        return
    e, u = r["estimate"], r["options"][0]["usage"]
    print(f"{e['title']}: {e['lectures']} lectures, {e['lectures_left']} still to read "
          f"({e['words_left']:,} words).")
    print(f"Preparing it needs about {e['prep_calls']} model calls. Each project spec later needs 1 call.")
    if u["five_hour"] is not None:
        print(f"Your usage now: 5-hour {u['five_hour']:.0f}% (resets {usage.fmt_reset(u['five_hour_resets'])}), "
              f"weekly {u['seven_day'] or 0:.0f}% (resets {usage.fmt_reset(u['seven_day_resets'])}).")
    else:
        print("Your usage: not seen yet (it appears after Claude Code shows the deepend status line).")
    src = r["options"][0]["rate_source"]
    print(f"Cost per call: {'measured on your plan' if src == 'measured' else 'careful default (rough)'}.\n")
    for o in r["options"]:
        print(f"  {o['label']:9} {o['calls_now']:3} calls now (~{o['pct_now']}% of your 5-hour window), "
              f"about {o['runs']} run(s) in total — {o['why']}")
    if r["options"][0]["weekly_guard"]:
        print("\n  Your weekly usage is high. deepend keeps every run very small until it resets.")


def cmd_pace(args) -> None:
    from . import usage
    root = home(args.home)
    slug = resolve_course(root, args.course)
    usage.set_pace(root, slug, args.pace)
    print(f"{slug}: pace {args.pace}")


def brief(root: Path) -> str:
    """Short context for the start of a Claude Code session (SessionStart hook)."""
    from . import status, tools, usage
    from .pipeline import load_learner
    lines = ["deepend session brief (for the tutor; greet in one line, then offer the next action):"]
    for slug in list_courses(root):
        c = read_json(course_dir(root, slug) / "course.json")
        n_lec = sum(1 for _ in iter_lectures(c))
        n_dig = len(list((course_dir(root, slug) / "lectures").glob("L*.json")))
        if n_dig < n_lec or not (course_dir(root, slug) / "projects.json").exists():
            lines.append(f"- {slug}: preparation not finished ({n_dig}/{n_lec} lectures read). "
                         f"Offer to continue with: deepend prepare {slug}")
            continue
        lines += _brief_course(root, slug)
    if not list_courses(root):
        lines.append("- no courses yet: suggest /deepend:add")
    s = status.read(root)
    if s.get("state") == "running":
        lines.append(f"- a job is running: {s.get('job')} · {s.get('phase')}")
    u = usage.current(root)
    if u.get("five_hour"):
        lines.append(f"- plan usage: 5-hour {u['five_hour'].get('used_percentage', 0):.0f}%, "
                     f"weekly {(u.get('seven_day') or {}).get('used_percentage', 0):.0f}%")
    if not load_learner(root):
        lines.append("- learner.md is empty: at a calm moment, offer to fill it in (2 minutes)")
    return "\n".join(lines)


def _brief_course(root: Path, slug: str) -> list[str]:
    """Brief lines for one prepared course: progress, where the learner stopped, and what is due."""
    from . import tools
    done = sum(1 for x in tools.projects(root, slug)
               if tools.status_of(load_state(root, slug), x["id"]) in ("done", "skipped"))
    total = len(tools.projects(root, slug))
    r = tools.resume_point(root, slug, start_session=False)
    if not r["project"]:
        return [f"- {slug}: {done}/{total} projects; course complete"]
    line = f"- {slug}: {done}/{total} projects; now: {r['project']} {r['title']} ({r['status']})"
    if r["steps_done"]:
        line += f"; {r['steps_done']} steps done, last: {r['last_step']}"
    out = [line]
    if r["reviews_due"]:
        out.append(f"- {slug}: {r['reviews_due']} concepts due for review: offer /deepend:review first (3 to 5 minutes)")
    if r["learner_changed_after_spec"]:
        out.append(f"- {slug}: learner.md changed after the spec of {r['project']} was written: adapt its examples")
    return out


def brief_library() -> str:
    """The brief for a session that starts outside a course folder. This hook runs in every Claude Code session,
    also sessions that have nothing to do with learning, so it adds one short line and no tutor instructions.
    The tutor skill starts by itself when the learner asks for a course."""
    from . import library, tools
    items = [c for c in library.courses() if c["ready"]]
    if not items:
        return ""
    due = 0
    for c in items[:4]:
        try:
            due += len(tools.kb_due(Path(c["folder"])))
        except Exception:  # noqa: BLE001  (a broken course must not break every session start)
            pass
    courses = f"{len(items)} course{'s' if len(items) != 1 else ''}"
    review = f", {due} idea{'s' if due != 1 else ''} due for review" if due else ""
    return (f"deepend: {courses}{review}. Only if the learner asks about learning: /deepend:learn continues "
            f"'{items[0]['slug']}'.")


def cmd_brief(args) -> None:
    """Claude Code runs this at session start. Output: the structured hook format, so Claude Code adds
    the brief to the session context. --text prints plain text instead."""
    from .store import is_workspace
    root = home(args.home)
    text = brief(root) if is_workspace(root) else brief_library()
    if not text:
        return   # no deepend folder and no courses: add nothing to the session
    if _plugin_mode() and is_workspace(root):      # only in a course folder: a session there is for learning
        text += "\n- tutor rules: use the deepend:tutor skill in this session."
    if args.text:
        print(text)
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


def cmd_feedback(args) -> None:
    from . import feedback
    if args.send:
        print(feedback.send(Path(args.send).expanduser(), open_browser=not args.no_browser))
        return
    text = feedback.build(home(args.home), note=args.note or "")
    path = feedback.save(text)
    print(text)
    print(f"\nSaved on this computer: {redact_home(path)}. Nothing was sent.")
    print(f"To send it as a public GitHub issue (only after the learner says yes): deepend feedback --send {redact_home(path)}")


def redact_home(p) -> str:
    return str(p).replace(str(Path.home()), "~")


def cmd_doctor(args) -> None:
    from .doctor import report
    text, code = report(home(args.home))
    print(text)
    if code:
        raise SystemExit(code)


def cmd_statusline(args) -> None:
    from . import status
    root = home(args.home)
    if not args.install:
        return status.statusline_main(root)
    path = Path.home() / ".claude" / "settings.json"
    data = read_json(path, {}) or {}
    current = (data.get("statusLine") or {}).get("command", "")
    if current and "deepend" not in current:
        print(f"You already have a status line in {path}:\n  {current}\n"
              f"To show deepend too, add this to the end of your script's output:\n  {_statusline_cmd(root)}")
        return
    if path.exists():
        shutil.copy2(path, path.with_suffix(".json.deepend-backup"))
    data["statusLine"] = {"type": "command", "command": f'"{sys.executable}" -m deepend statusline', "refreshInterval": 2}
    write_json(path, data)
    print(f"Status line added to {path} (backup: settings.json.deepend-backup). Restart Claude Code to see it.")


def _find_course_folder(args) -> None:
    """A command that names a course works from any folder: deepend finds that course's folder."""
    from .store import is_workspace, locate
    name = getattr(args, "course", None)
    if not name or getattr(args, "home", None) or os.environ.get("DEEPEND_HOME") or getattr(args, "cmd", "") in (
            ("add", "topic", "ingest") + _sites.COMMANDS):
        return
    root = home()
    if is_workspace(root):
        try:
            resolve_course(root, name)
            return
        except SystemExit:
            pass
    hit = locate(name)
    if hit:
        args.home = str(hit[0])


def cmd_mcp(args) -> None:
    from .mcp_server import main
    main(args.home)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="deepend", description="Turn any course into build-first projects.")
    ap.add_argument("--home", help="workspace folder (default: $DEEPEND_HOME, else the workspace that holds the "
                                   "current folder, else the current folder)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd")
    _add = sub.add_parser
    sub.add_parser = lambda *a, **k: _add(*a, parents=[common], **k)

    def src_args(p):
        p.add_argument("source", help="a link (YouTube, a docs page, a tutorial), a folder, or a .zip file")
        p.add_argument("--title")
        p.add_argument("--slug")
        p.add_argument("--lang", default="en", help="caption language (default en)")
        p.add_argument("--split-chapters", default="auto", choices=["auto", "yes", "no"],
                       help="YouTube: split one long video into lectures by its chapters")

    def prep_args(p):
        p.add_argument("--repo", help="course code repository folder, used for the glossary")
        p.add_argument("--force", action="store_true", help="redo steps that are already done")
        p.add_argument("--steps", help="comma list: digest,plan,modules,specs,index")

    p = sub.add_parser("project-dir", help="print (and make) the folder where the learner builds a project")
    p.add_argument("course")
    p.add_argument("project")
    p.set_defaults(fn=cmd_project_dir)

    p = sub.add_parser("courses", help="list your courses, newest first")
    p.set_defaults(fn=cmd_courses)

    p = sub.add_parser("open", help="open Claude Code in a course folder to start or resume learning")
    p.add_argument("name", nargs="?", help="course name or number from 'deepend courses' (default: the newest)")
    p.add_argument("--new-window", action="store_true", help="open a new terminal window")
    p.set_defaults(fn=cmd_open)

    p = sub.add_parser("library", help="split an older multi-course folder, or add a course folder to the list")
    p.add_argument("action", choices=["split", "adopt", "where"])
    p.add_argument("path", nargs="?")
    p.set_defaults(fn=cmd_library)

    p = sub.add_parser("install-shim", help="make `deepend` work in any terminal window")
    p.set_defaults(fn=cmd_install_shim)

    p = sub.add_parser("watch", help="open the live progress page in the browser")
    p.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_watch)

    p = sub.add_parser("events", help="print what deepend is doing (with --follow: keep printing, for Claude Code)")
    p.add_argument("--follow", action="store_true")
    p.add_argument("--interval", type=float, default=3.0)
    p.set_defaults(fn=cmd_events)

    p = sub.add_parser("where", help="print the folder of a course (or of this folder's course), or 'none'")
    p.add_argument("name", nargs="?", help="course name")
    p.set_defaults(fn=cmd_where)

    p = sub.add_parser("init", help="make this folder a deepend workspace")
    p.add_argument("--force", action="store_true",
                   help="update CLAUDE.md and the commands to this version (keeps style.md and learner.md)")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("add", help="ingest + prepare in one run (good for overnight)")
    src_args(p); prep_args(p)
    p.add_argument("--no-prepare", action="store_true", help="ingest only; /deepend:add then asks about pace")
    p.add_argument("--link-prefix", help="web pages: only follow lesson links under this path")
    p.add_argument("--also", action="append", help="web pages: one more source link (repeat for more)")
    p.add_argument("--max-pages", type=int, help="web pages: the most pages to read (default 60)")
    p.set_defaults(fn=cmd_add)

    p = sub.add_parser("topic", help="find free sources for a topic, then build a course from the ones you pick")
    p.add_argument("topic", help='what to learn, for example "langchain"')
    p.add_argument("--pick", help="the numbers of the sources to use, for example 1,3")
    p.add_argument("--max-pages", type=int, help="the most pages to read (default 60)")
    p.add_argument("--title")
    p.add_argument("--slug")
    p.add_argument("--lang", default="en")
    p.add_argument("--split-chapters", default="auto", choices=["auto", "yes", "no"])
    p.add_argument("--link-prefix", help=argparse.SUPPRESS)
    p.add_argument("--no-prepare", action="store_true")
    prep_args(p)
    p.set_defaults(fn=cmd_topic)

    p = sub.add_parser("feedback", help="a short report for a GitHub issue: versions, system, doctor, where you "
                                        "stopped; no course text. Sent only with --send")
    p.add_argument("--note", help="what happened, in the learner's words")
    p.add_argument("--send", metavar="REPORT", help="send this saved report as a GitHub issue")
    p.add_argument("--no-browser", action="store_true", help="with --send: print the issue address only")
    p.set_defaults(fn=cmd_feedback)

    p = sub.add_parser("key", help="save a key for a free service (Firecrawl) on this computer, in a local page")
    p.add_argument("service", choices=["firecrawl"])
    p.add_argument("--remove", action="store_true", help="delete the saved key")
    p.add_argument("--status", action="store_true", help="say if a key is set (never prints the key)")
    p.add_argument("--no-browser", action="store_true", help="print the page address, do not open it")
    p.add_argument("--timeout", type=int, default=600, help="seconds to wait for the page (default 600)")
    p.set_defaults(fn=cmd_key)


    p = sub.add_parser("ingest", help="ingest only")
    p.add_argument("kind", choices=["youtube", "folder", "pages"] + list(_sites.COMMANDS if SITES else ()))
    src_args(p)
    p.set_defaults(fn=cmd_ingest)

    p = sub.add_parser("prepare", help="digest, plan, specs, index for an ingested course")
    p.add_argument("course", nargs="?")
    prep_args(p)
    p.set_defaults(fn=cmd_prepare)

    p = sub.add_parser("spec", help="write the spec for one project now")
    p.add_argument("course")
    p.add_argument("project")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_spec)

    p = sub.add_parser("status", help="show courses and project progress")
    p.add_argument("course", nargs="?")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("search", help="search transcripts")
    p.add_argument("query")
    p.add_argument("--course")
    p.add_argument("-k", type=int, default=5)
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("check", help="run the 'run' checks of a project; prints only what matters")
    p.add_argument("course"); p.add_argument("project")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("--approve", help="check IDs whose commands the learner saw and approved, for example c2,c3")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("chaos", help="copy a working build for chaos mode; prints the copy path")
    p.add_argument("course"); p.add_argument("project")
    p.set_defaults(fn=cmd_chaos)

    p = sub.add_parser("modules", help="plan the modules of a course (one model call); --show prints the plan")
    p.add_argument("course")
    p.add_argument("--force", action="store_true")
    p.add_argument("--show", action="store_true")
    p.add_argument("--listed-hours", type=float, help="the hours the course page lists; the plan aims at half")
    p.set_defaults(fn=cmd_modules)

    p = sub.add_parser("learner", help="the learner model of a course: mastery, pace, time left (no tokens)")
    p.add_argument("course", nargs="?")
    p.set_defaults(fn=cmd_learner)

    p = sub.add_parser("lesson", help="write and open the reading page of a module (1 model call the first time)")
    p.add_argument("course", nargs="?")
    p.add_argument("module", nargs="?", help="module id, for example m03; default: the next module")
    p.add_argument("--force", action="store_true", help="write the lesson again")
    p.add_argument("--all", action="store_true", help="every module (1 model call each)")
    p.add_argument("--no-open", action="store_true", help="do not open the browser")
    p.set_defaults(fn=cmd_lesson)

    p = sub.add_parser("overview", help="the course overview: modules, projects, time, free tools (no tokens)")
    p.add_argument("course")
    p.set_defaults(fn=cmd_overview)

    p = sub.add_parser("kb", help="knowledge base notes: add or update a note, list due reviews, record a review")
    p.add_argument("action", choices=["add", "due", "result"])
    p.add_argument("concept", nargs="?")
    p.add_argument("--correct", action="store_true", help="result: the review answer was correct")
    p.add_argument("--wrong", action="store_true", help="result: the review answer was wrong")
    p.add_argument("--limit", type=int, default=5, help="due: at most this many concepts (default 5)")
    for f in ("course", "project", "failure", "my-words", "when", "used", "source", "quiz"):
        p.add_argument(f"--{f}")
    p.add_argument("--status", choices=["learning", "mastered"])
    p.set_defaults(fn=cmd_kb)

    p = sub.add_parser("publish", help="push a project to its own GitHub repository (private by default)")
    p.add_argument("course"); p.add_argument("project")
    p.add_argument("--public", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_publish)

    p = sub.add_parser("notion", help="render Notion pages locally; the tutor pushes only changed pages")
    p.add_argument("action", choices=["render", "set-id", "mark-synced"])
    p.add_argument("key", nargs="?", help="set-id: page key; mark-synced: comma list of keys (empty = all)")
    p.add_argument("value", nargs="?", help="set-id: the Notion page or database id")
    p.add_argument("--all", action="store_true", help="render: list every page, not only changed ones")
    p.add_argument("--lesson", help="render: also these lessons before they are done (comma list, for example m03)")
    p.set_defaults(fn=cmd_notion)

    p = sub.add_parser("estimate", help="cost of preparing a course, your usage now, and pace options")
    p.add_argument("course")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_estimate)

    p = sub.add_parser("pace", help="set the pace for a course: miserly, balanced, or fast")
    p.add_argument("course")
    p.add_argument("pace", choices=["miserly", "balanced", "fast"])
    p.set_defaults(fn=cmd_pace)

    p = sub.add_parser("doctor", help="check the setup and print one fix for each problem")
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("brief", help="short session brief (Claude Code runs this at session start)")
    p.add_argument("--text", action="store_true", help="plain text instead of the hook JSON format")
    p.set_defaults(fn=cmd_brief)

    p = sub.add_parser("statusline", help="print the progress line (Claude Code status line runs this)")
    p.add_argument("--install", action="store_true",
                   help="also show it in every Claude Code session (adds it to ~/.claude/settings.json)")
    p.set_defaults(fn=cmd_statusline)

    p = sub.add_parser("mcp", help="run the MCP server (stdio)")
    p.set_defaults(fn=cmd_mcp)

    args = ap.parse_args(argv)
    _find_course_folder(args)
    if not getattr(args, "fn", None):   # `deepend` alone: pick a course and open it
        from . import library
        return library.menu() if sys.stdin.isatty() else print(library.table(library.courses()))
    args.fn(args)


if __name__ == "__main__":
    main()
