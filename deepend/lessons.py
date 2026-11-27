"""The reading page of a module: a short lesson that the learner reads before the mini build.

One model call writes the lesson text from the corrected transcripts of the module's lectures, the first time
the learner reaches the module. The text is plain Markdown in a fixed layout. The same Markdown is the source
for three things, so nothing is written twice:
  1. the HTML reading page (a fixed template, no tokens), with "select text and ask your tutor";
  2. the Notion page of the lesson (`deepend notion render`);
  3. the tutor's own view of the lesson (`get_lesson`), one part at a time.
"""
from __future__ import annotations

import html
import math
import re
from pathlib import Path

from . import prompts
from .store import course_dir, is_single, iter_lectures, read_json, write_json, write_text

READ_WPM = 200          # reading speed for the time estimate
WORDS_PER_VIDEO_MIN = 22
WORDS_MIN, WORDS_MAX = 350, 1100
FIXED = ("The idea in 3 lines", "Check yourself")   # the first and the last heading of every lesson
CITE = re.compile(r"\[\[(L\d+)@(\d{1,3}:\d{2}(?::\d{2})?)\]\]")


def lesson_dir(root: Path, slug: str) -> Path:
    return course_dir(root, slug) / "lessons"


def page_dir(root: Path, slug: str) -> Path:
    """Where the learner finds the HTML pages: lessons/ in the course folder."""
    return root / "lessons" if is_single(root) else root / "lessons" / slug


def _module(root: Path, slug: str, module_id: str | None) -> tuple[dict, dict]:
    from . import modules as mod
    plan = read_json(course_dir(root, slug) / "modules.json", None)
    if not plan:
        raise SystemExit(f"No module plan for {slug} yet. Run: deepend modules {slug}")
    if not module_id:
        nxt = mod.next_module(root, slug)
        module_id = nxt["id"] if nxt else plan["modules"][-1]["id"]
    m = next((m for m in plan["modules"] if m["id"] == module_id), None)
    if not m:
        raise SystemExit(f"No module {module_id} in {slug}. Run: deepend overview {slug}")
    return plan, m


BEGINNER = re.compile(r"beginner|new to (?:this|coding|ai|tech)|second language|english is (?:not|my second)|esl\b|"
                      r"avoid(?:s)? code|no coding|not technical|non-technical|reads? slowly|adhd", re.I)
BEGINNER_MAX = 320


def is_beginner(learner: str) -> bool:
    return bool(BEGINNER.search(learner or ""))


def target_words(module: dict, beginner: bool = False) -> int:
    n = int(min(WORDS_MAX, max(WORDS_MIN, round(module.get("video_minutes", 0) * WORDS_PER_VIDEO_MIN, -1))))
    return min(n, BEGINNER_MAX) if beginner else n


def _seconds(ts: str) -> int:
    n = 0
    for part in ts.split(":"):
        n = n * 60 + int(part)
    return n


def _cites(text: str, course: dict, lectures: dict) -> str:
    """[[L003@04:12]] becomes a source line with the lecture title and a link. An unknown lecture is removed."""
    from .pipeline import time_link

    def one(m):
        lec = lectures.get(m.group(1))
        if not lec:
            return ""
        label = f'course video "{lec["title"]}", {m.group(2)}'
        link = time_link(course, lec, _seconds(m.group(2)))
        return f"*Source: [{label}]({link})*" if link else f"*Source: {label}*"
    return CITE.sub(one, text)


def _setup_markdown(module: dict) -> str:
    """The setup module has no lectures: its page is made by code (no tokens). The tutor gives the install
    steps live from the official docs, because install commands change."""
    lines = ["## The idea in 3 lines", "",
             "1. You set up your free tools one time, before the first lesson.",
             "2. Each tool replaces a paid service of the course.",
             "3. Your tutor gives you each step from the official install page.", ""]
    for s in module.get("setup") or []:
        lines += [f"## {s['name']}", "", str(s.get("why") or "You use it in the builds."), ""]
    lines += ["## Check yourself", "", "**Q:** Why do you set up the tools before the first lesson?",
              "**A:** Then every build works on the free path from the start.", ""]
    return "\n".join(lines)


def compose(plan: dict, module: dict, body: str) -> str:
    """The full lesson Markdown: the title and the build line come from the module plan, not from the model."""
    words = len(re.sub(r"[#*`>\[\]()]", " ", body).split())
    minutes = max(1, math.ceil(words / READ_WPM))
    return "\n".join([
        f"# {module['title']}", "",
        f"> **Read:** about {minutes} minutes. **Then you build:** {module['mini_build']}", "",
        body.strip(), "",
        "## Now build", "",
        f"{module['mini_build']}", "",
        f"You have about {module['minutes']} minutes for the module. Say \"ready\" to your tutor to start.", ""])


def clean(body: str) -> str:
    """Keep the fixed layout: only H2 headings from the model, the fixed first and last heading present."""
    body = re.sub(r"^#\s+.*\n", "", body.strip() + "\n", count=1) if body.lstrip().startswith("# ") else body.strip() + "\n"
    body = re.sub(r"^#{3,}\s+", "### ", body, flags=re.M)
    heads = re.findall(r"^## (.+)$", body, re.M)
    if FIXED[0] not in heads:
        body = f"## {FIXED[0]}\n\n" + body
    if len(heads) < 2:
        raise ValueError("the lesson has no sections")
    return body


def build(root: Path, slug: str, module_id: str | None = None, force: bool = False, backend=None) -> dict:
    """Write the lesson of one module (Markdown and HTML). One model call the first time; none after that."""
    from .llm import LLMError, extract_tag, make_backend
    from .pipeline import load_digests, load_learner
    from .store import load_config
    plan, module = _module(root, slug, module_id)
    md_path = lesson_dir(root, slug) / f"{module['id']}.md"
    body_path = lesson_dir(root, slug) / f"{module['id']}.body.md"
    key_path = lesson_dir(root, slug) / f"{module['id']}.json"
    key = {"lectures": module.get("lectures", []), "setup": [s.get("name") for s in module.get("setup") or []]}
    course = read_json(course_dir(root, slug) / "course.json")
    made = False
    if force or not body_path.exists() or read_json(key_path, None) != key:   # a changed module plan: write it again
        lectures = {lec["id"]: lec for _, lec in iter_lectures(course)}
        if not module.get("lectures"):
            body = _setup_markdown(module)
        else:
            cfg = load_config(root)
            dg = load_digests(root, slug)
            blocks, words = [], 0
            for lid in module["lectures"]:
                d, lec = dg.get(lid) or {}, lectures.get(lid, {"title": lid})
                text = d.get("corrected") or ""
                if words + len(text.split()) > cfg["max_words_per_spec_call"]:
                    text = "SUMMARY ONLY (transcript too long):\n- " + "\n- ".join(d.get("summary", []))
                words += len(text.split())
                vis = "; ".join(f"{v.get('at')}: {v.get('why')}" for v in d.get("visual_only", []))
                blocks.append(f'<lecture id="{lid}" title="{lec["title"]}">\nOn screen only: {vis or "nothing"}\n\n{text}\n</lecture>')
            style = (root / "style.md").read_text(encoding="utf-8") if (root / "style.md").exists() else "Plain, short sentences."
            tools = "; ".join(f"{t['name']} -> {t['free_path']}" for t in plan.get("tools", []) if t.get("free_path")) or "none"
            backend = backend or make_backend({**cfg, "max_calls_per_run": 1}, root, "lesson")
            learner = load_learner(root) or ""
            beginner = is_beginner(learner)
            if beginner:
                style += ("\nThis learner is a beginner or reads in a second language: sentences of 12 words or "
                          "fewer, the most common words, 2 or 3 parts only, and one example for each part.")
            raw = backend.complete(prompts.LESSON.format(
                course_title=course["title"], module_title=module["title"], mode=module.get("mode", "tool_build"),
                mini_build=module["mini_build"], concepts=", ".join(module.get("concepts", [])) or "-",
                words=target_words(module, beginner), learner=learner or "(empty)", free_paths=tools,
                style=style, lectures="\n\n".join(blocks)), tier="smart", max_tokens=8000)
            body = extract_tag(raw, "lesson")
            if not body:
                raise LLMError(f"{module['id']}: model output has no <lesson> block")
            try:
                body = clean(_cites(body, course, lectures))
            except ValueError as e:
                raise LLMError(f"{module['id']}: {e}")
        write_text(body_path, body.strip() + "\n")
        write_json(key_path, key)
        made = True
    # the title, the build line, and the minutes always come from the current module plan (no tokens)
    md = compose(plan, module, body_path.read_text(encoding="utf-8"))
    write_text(md_path, md)
    real = [m["id"] for m in plan["modules"] if m["id"] != "m00"]
    position = "Setup" if module["id"] == "m00" else f"Module {real.index(module['id']) + 1} of {len(real)}"
    page = page_dir(root, slug) / f"{module['id']}.html"
    keep_out_of_git(root)
    write_text(page, render_html(md, course=course["title"], module=module["id"], position=position,
                                 nav=outline_nav(root, slug, module["id"]), course_id=slug,
                                 notion=notion_link(root, slug, module["id"])))
    refresh(root, slug)   # the other pages get the link to this page
    return {"module": module["id"], "title": module["title"], "markdown": str(md_path), "page": str(page),
            "made": made, "read_minutes": read_minutes(md)}


def keep_out_of_git(root: Path) -> None:
    """Lessons are course content: for personal study only. An older course folder gets the ignore line."""
    gi = root / ".gitignore"
    if gi.exists() and "lessons/" not in gi.read_text(encoding="utf-8").split():
        with gi.open("a", encoding="utf-8") as f:
            f.write("\nlessons/\n")


def read_minutes(md: str) -> int:
    m = re.search(r"\*\*Read:\*\* about (\d+) minutes", md)
    return int(m.group(1)) if m else 5


def parts(md: str) -> list[dict]:
    """The lesson cut at its H2 headings: [{"n", "title", "text"}]. Part 0 is the title block."""
    out, cur = [], {"n": 0, "title": "", "text": []}
    for line in md.splitlines():
        if line.startswith("## "):
            out.append(cur)
            cur = {"n": len(out), "title": line[3:].strip(), "text": []}
        else:
            cur["text"].append(line)
    out.append(cur)
    return [{**p, "text": "\n".join(p["text"]).strip()} for p in out]


def outline(root: Path, slug: str, module_id: str | None = None, part: int | str = 0) -> dict | None:
    """For the tutor. part=0: the titles of the parts (few tokens). part=N or a title: the text of that part."""
    _, module = _module(root, slug, module_id)
    md_path = lesson_dir(root, slug) / f"{module['id']}.md"
    if not md_path.exists():
        return None
    md = md_path.read_text(encoding="utf-8")
    ps = parts(md)
    if part:
        hit = next((p for p in ps if p["n"] == part or str(part).strip().lower() == p["title"].lower()), None)
        return hit or {"error": f"No part {part}. Parts: " + "; ".join(f"{p['n']} {p['title']}" for p in ps[1:])}
    page = page_dir(root, slug) / f"{module['id']}.html"
    return {"module": module["id"], "title": module["title"], "read_minutes": read_minutes(md),
            "page": str(page) if page.exists() else "", "parts": [{"n": p["n"], "title": p["title"]} for p in ps[1:]]}


# ---------------------------------------------------------------- Markdown to HTML (the lesson subset)

def _inline(text: str) -> str:
    codes: list[str] = []

    def keep(m):
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"
    text = re.sub(r"`([^`\n]+)`", keep, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                  lambda m: f'<a href="{m.group(2).replace(chr(34), "%22")}" target="_blank" rel="noopener">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


def _blocks(lines: list[str]) -> str:
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
        elif line.startswith("### "):
            out.append(f"<h3>{_inline(line[4:].strip())}</h3>")
            i += 1
        elif line.startswith(">"):
            j = i
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            out.append("<blockquote><p>" + _inline(" ".join(l.lstrip("> ").strip() for l in lines[i:j])) + "</p></blockquote>")
            i = j
        elif re.match(r"\*\*Q:\*\*", line):
            q, j, a = line[len("**Q:**"):].strip(), i + 1, []
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and lines[j].startswith("**A:**"):
                a.append(lines[j][len("**A:**"):].strip())
                j += 1
                while j < len(lines) and lines[j].strip() and not re.match(r"\*\*Q:\*\*|## ", lines[j]):
                    a.append(lines[j].strip())
                    j += 1
            out.append(f'<details><summary>{_inline(q)} <span class="hint">Answer first, then open.</span></summary>'
                       f"<p>{_inline(' '.join(a))}</p></details>")
            i = j
        elif re.match(r"(\d+\.|[-*])\s+", line):
            ordered = line[0].isdigit()
            items, j = [], i
            pat = r"\d+\.\s+" if ordered else r"[-*]\s+"
            while j < len(lines) and (re.match(pat, lines[j]) or (lines[j].startswith("  ") and lines[j].strip())):
                if re.match(pat, lines[j]):
                    items.append(re.sub("^" + pat, "", lines[j]).strip())
                else:
                    items[-1] += " " + lines[j].strip()
                j += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + f"</{tag}>")
            i = j
        else:
            j = i
            while j < len(lines) and lines[j].strip() and not re.match(r"```|### |>|\*\*Q:\*\*|(\d+\.|[-*])\s+", lines[j]):
                j += 1
            text = " ".join(l.strip() for l in lines[i:j])
            cls = ' class="source"' if text.startswith("*Source:") else ""
            out.append(f"<p{cls}>{_inline(text)}</p>")
            i = max(j, i + 1)
    return "\n".join(out)


def outline_nav(root: Path, slug: str, module_id: str) -> dict:
    """The course outline for the side of a reading page: milestones, modules with their state, and the
    module before and after. A module is a link when its page exists."""
    from .store import load_state
    plan = read_json(course_dir(root, slug) / "modules.json")
    recs = load_state(root, slug).get("modules", {})
    pdir = page_dir(root, slug)
    arcs = {a["id"]: a["title"] for a in plan.get("milestones", [])}
    items = []
    for m in plan["modules"]:
        s = recs.get(m["id"], {}).get("status")
        items.append({"id": m["id"], "title": m["title"], "minutes": m["minutes"],
                      "group": "Start" if m["id"] == "m00" else arcs.get(m.get("arc"), "Modules"),
                      "state": "done" if s in ("done", "skipped") else "now" if s == "in_progress" else "todo",
                      "href": f"{m['id']}.html" if (pdir / f"{m['id']}.html").exists() or m["id"] == module_id else ""})
    i = next((k for k, x in enumerate(items) if x["id"] == module_id), 0)
    return {"course": plan.get("title", ""), "items": items, "here": module_id,
            "done": sum(1 for x in items if x["state"] == "done"), "total": len(items),
            "prev": items[i - 1] if i > 0 else None, "next": items[i + 1] if i + 1 < len(items) else None,
            "group": items[i]["group"] if items else ""}


def _outline_html(nav: dict) -> str:
    e = html.escape
    pct = round(100 * nav["done"] / max(1, nav["total"]))
    out = [f'<div class="course">{e(nav["course"])}</div>',
           f'<div class="count">{nav["done"]} of {nav["total"]} modules done</div>',
           f'<div class="meter"><i style="width:{pct}%"></i></div>']
    group = None
    for x in nav["items"]:
        if x["group"] != group:
            group = x["group"]
            out.append(f"<h4>{e(group)}</h4>")
        cls = " ".join(c for c in (x["state"] if x["state"] != "todo" else "", "here" if x["id"] == nav["here"] else "") if c)
        dot = f'<span class="dot">{"✓" if x["state"] == "done" else ""}</span>'
        inner = f'{dot}<span>{e(x["title"])}</span><span class="min">{x["minutes"]} min</span>'
        out.append(f'<a class="{cls}" href="{e(x["href"], quote=True)}">{inner}</a>' if x["href"]
                   else f'<div class="item {cls}" title="Your tutor opens this page when you reach it.">{inner}</div>')
    return "\n".join(out)


def _notion_html(n: dict) -> str:
    """The Notion buttons in the top bar: only for a learner who syncs to Notion."""
    if not n.get("on"):
        return ""
    if n.get("done") or n.get("url"):   # a done lesson syncs by itself when its check mark appears
        out = '<span class="tool" title="This lesson goes to Notion when its module is done.">Saved to Notion</span>' \
            if n.get("done") else ""
    else:
        out = ('<button class="tool" id="sync" type="button" data-module="' + html.escape(n.get("module", ""), quote=True)
               + '" title="Done lessons go to Notion by themselves. This sends this lesson now.">Save to Notion now</button>')
    if n.get("url"):
        out = (f'<a class="tool" href="{html.escape(n["url"], quote=True)}" target="_blank" rel="noopener">'
               "Open in Notion</a> " + out)
    return out


def _pager_html(nav: dict) -> str:
    e = html.escape

    def one(x, cls, label):
        if not x:
            return "<span></span>" if cls == "prev" else '<span class="next"><small>End of the course</small>The capstones are next.</span>'
        body = f"<small>{label}</small>{e(x['title'])}"
        return (f'<a class="{cls}" href="{e(x["href"], quote=True)}">{body}</a>' if x["href"]
                else f'<span class="{cls}">{body}<small>Your tutor opens it after this build.</small></span>')
    return f'<div class="pager">{one(nav["prev"], "prev", "← Before")}{one(nav["next"], "next", "Next →")}</div>'


def notion_link(root: Path, slug: str, module_id: str) -> dict:
    """{"on": the learner syncs to Notion, "url": the Notion page of this lesson if it was synced,
    "done": the module is done, so its lesson syncs by itself}."""
    from .store import load_state
    from .tools import notion_ids
    ids = notion_ids(root)
    pid = (ids.get("courses", {}).get(slug, {}) or {}).get(f"lesson.{module_id}", "")
    done = load_state(root, slug).get("modules", {}).get(module_id, {}).get("status") == "done"
    return {"on": bool(ids.get("root")), "url": f"https://www.notion.so/{pid.replace('-', '')}" if pid else "",
            "done": done, "module": module_id}


def refresh(root: Path, slug: str) -> int:
    """Render every existing lesson again, so the outline shows the current progress. No tokens."""
    plan = read_json(course_dir(root, slug) / "modules.json", None)
    ldir = lesson_dir(root, slug)
    if not plan or not ldir.exists():
        return 0
    course = read_json(course_dir(root, slug) / "course.json", {})
    real = [m["id"] for m in plan["modules"] if m["id"] != "m00"]
    n = 0
    for m in plan["modules"]:
        md_path = ldir / f"{m['id']}.md"
        if not md_path.exists():
            continue
        position = "Setup" if m["id"] == "m00" else f"Module {real.index(m['id']) + 1} of {len(real)}"
        write_text(page_dir(root, slug) / f"{m['id']}.html",
                   render_html(md_path.read_text(encoding="utf-8"), course=course.get("title", ""), module=m["id"],
                               position=position, nav=outline_nav(root, slug, m["id"]), course_id=slug,
                               notion=notion_link(root, slug, m["id"])))
        n += 1
    return n


def render_html(md: str, course: str = "", module: str = "", position: str = "", nav: dict | None = None,
                course_id: str = "", notion: dict | None = None) -> str:
    """The reading page: the fixed template plus the lesson. Self-contained: no network, no outside files.
    The layout is a course player: the outline with progress on the left, the lesson on the right, and
    "before" and "next" at the end."""
    ps = parts(md)
    head = ps[0]["text"].splitlines()
    title = next((l[2:].strip() for l in head if l.startswith("# ")), "Lesson")
    body = [f"<h1>{_inline(title)}</h1>", _blocks([l for l in head if not l.startswith("# ")])]
    n = 0
    for p in ps[1:]:
        numbered = p["title"] not in FIXED and p["title"] != "Now build"
        n += 1 if numbered else 0
        chip = f'<span class="n">{n}</span>' if numbered else ""
        cls = ' class="build"' if p["title"] == "Now build" else ""
        body.append(f'<section{cls} data-title="{html.escape(p["title"], quote=True)}">\n'
                    f"<h2>{chip}<span>{_inline(p['title'])}</span></h2>\n{_blocks(p['text'].splitlines())}\n</section>")
    template = (Path(__file__).parent / "assets" / "lesson.html").read_text(encoding="utf-8")
    nav = nav or {"course": course, "items": [], "here": module, "done": 0, "total": 0, "prev": None, "next": None, "group": ""}
    fill = {"title": html.escape(title, quote=True), "course": html.escape(course), "module": html.escape(module, quote=True),
            "position": html.escape(position), "minutes": str(read_minutes(md)), "body": "\n".join(body),
            "outline": _outline_html({**nav, "course": nav.get("course") or course}),
            "pager": _pager_html(nav) if nav["items"] else "",
            "crumb": html.escape(" · ".join(x for x in (nav.get("group"), position) if x)),
            "course_id": html.escape(course_id, quote=True),
            "notion": _notion_html(notion or {})}
    return re.sub(r"\{\{(\w+)\}\}", lambda m: fill.get(m.group(1), ""), template)
