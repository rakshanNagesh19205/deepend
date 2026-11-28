"""Topic mode: "deepend topic langchain" finds free sources, the learner picks, and deepend builds one course.

Step 1 (no --pick): search with Firecrawl (2 credits for each 10 results), follow up to 3 list pages one
level deep, remove paid courses and sites that need a sign-in, check the best sources (1 credit each, saved
for step 2), and print a numbered list. Zero Claude tokens. The tutor shows the list and the learner picks.
Step 2 (--pick 1,3): read the picked sources into one course (see deepend/ingest/pages.py).
"""
from __future__ import annotations

import json
import re

from . import firecrawl
from .ingest import pages
from .store import slugify, state_dir

QUERIES = ["{t} official documentation", "{t} tutorial for beginners", "{t} free course",
           "{t} full course video youtube", "best free resources to learn {t}"]
# Paid courses, trials, and sites that need a sign-in. The free-only rule removes them.
PAID = ("udemy.com", "coursera.org", "edx.org", "pluralsight.com", "linkedin.com", "skillshare.com",
        "masterclass.com", "datacamp.com", "educative.io", "udacity.com", "oreilly.com", "domestika.org",
        "codecademy.com", "teachable.com", "thinkific.com", "zerotomastery.io", "frontendmasters.com",
        "egghead.io", "manning.com", "packtpub.com", "amazon.", "maven.com", "gumroad.com", "deeplearning.ai",
        "simplilearn.com", "greatlearning.in", "brilliant.org", "scrimba.com", "skool.com", "patreon.com",
        "medium.com")   # medium: most good posts are behind a paywall
NOT_SOURCES = ("reddit.com", "quora.com", "stackoverflow.com", "x.com", "twitter.com", "facebook.com",
               "instagram.com", "tiktok.com", "discord.", "news.ycombinator.com", "google.com", "bing.com",
               "wikipedia.org")
FREE_HOSTS = ("youtube.com", "freecodecamp.org", "github.com", "github.io", "readthedocs.io",
              "developer.mozilla.org", "huggingface.co", "kaggle.com", "python.org", "learn.microsoft.com",
              "cloud.google.com", "docs.aws.amazon.com")
LIST_WORDS = re.compile(r"\b(best|top \d+|\d+ (?:best|free)|resources|awesome|roadmap|curated|list of|"
                        r"where to learn|how to learn|learning path)\b", re.I)
# Hosts where anyone can publish a copy of a project's docs. With the official site in the list, a copy there
# is left out: it is often old.
COPY_HOSTS = ("readthedocs.io", "mintlify.app", "gitbook.io", "netlify.app", "vercel.app", "github.io",
              "pages.dev", "readthedocs-hosted.com")
SIGNIN_WORDS = re.compile(r"\b(enroll(?: now| for free)?|sign up to (?:start|access|continue)|log ?in to (?:start|access|"
                          r"continue|view)|create (?:a|an|your) (?:free )?account to)\b", re.I)
_WORDS: list[str] = []    # the topic words of the current find(), for _blocked()
CHECK = 8          # sources to check before the list is shown (1 credit each, saved for the build)
LISTS = 3          # list pages to follow, one level deep


def _file(topic: str):
    return state_dir() / "topics" / f"{slugify(topic)}.json"


def _blocked(url: str) -> str:
    h = pages.host(url)
    path = url.split(pages.host(url), 1)[-1].split("?")[0]
    if any(p in h for p in PAID):
        return "paid"
    if any(p in h for p in NOT_SOURCES):
        return "other"
    if h.startswith(("reference.", "api.", "apidocs.", "pkg.", "pypi.")) or \
            re.search(r"/(api|reference|api-reference|apidocs)(/|$)", path, re.I):
        return "reference"
    if h.startswith("academy."):
        return "signin"
    if h == "github.com" and re.fullmatch(r"/[^/]+/[^/]+/?", path) and \
            any(re.fullmatch(rf"{w}(\.\w+)?", seg) for seg in path.strip("/").lower().split("/") for w in _WORDS):
        return "code"                             # the project's own source code, not lessons
    if path in ("", "/") and len(h.split(".")) <= 2 and not pages.is_video(url):
        return "home"                             # a product home page, not a lesson
    return ""


def _label(h: str) -> str:
    """docs.langchain.com -> langchain (the name in front of the top-level domain)."""
    parts = h.split(".")
    return parts[-2] if len(parts) >= 2 else h


def _is_copy(c: dict, official: set) -> bool:
    return bool(official) and any(c["host"].endswith(x) for x in COPY_HOSTS) and c["host"] != "github.com"


def _kind_of(url: str, title: str) -> str:
    if pages.is_video(url):
        return "video"
    if LIST_WORDS.search(title or "") or "awesome" in url.lower():
        return "list"
    h, path = pages.host(url), url.split(pages.host(url), 1)[-1]
    if re.match(r"docs?\.", h) or "readthedocs" in h or re.search(r"/(docs?|documentation)(/|$)", path, re.I):
        return "docs"
    return "tutorial"


def _score(c: dict, words: list[str]) -> float:
    s = 3 * c["hits"] + 2 * c["mentions"]
    h = c["host"]
    if any(w in h for w in words) and not any(h.endswith(x) for x in COPY_HOSTS):
        s += 3                                    # a site with the tool's name
    if c["kind"] == "docs":
        s += 2
    if any(f in h for f in FREE_HOSTS):
        s += 1
    if c["kind"] == "video" and "list=" in c["url"]:
        s += 1                                    # a playlist is a series
    return s


def find(topic: str, client: firecrawl.Client | None = None, reader: pages.Reader | None = None) -> dict:
    client = client or firecrawl.Client()
    reader = reader or pages.Reader(client=client)
    words = [w for w in re.findall(r"[a-z0-9]+", topic.lower()) if len(w) > 2] or [topic.lower()]
    _WORDS[:] = words
    cands: dict[str, dict] = {}
    left_out = {"paid": set(), "other": set(), "reference": set(), "signin": set(), "home": set(),
                "copy": set(), "code": set()}
    note = ""

    def add(url: str, title: str, how: str) -> None:
        url = pages.norm(url)
        why = _blocked(url)
        if why:
            left_out[why].add(url.split("://", 1)[-1].rstrip("/") if why == "code" else pages.host(url))
            return
        c = cands.setdefault(url, {"url": url, "title": title or "", "host": pages.host(url),
                                   "kind": _kind_of(url, title), "hits": 0, "mentions": 0})
        c["title"] = c["title"] or title
        c[how] += 1

    try:
        for q in QUERIES:
            for r in client.search(q.format(t=topic), limit=10):
                add(r["url"], r["title"], "hits")
    except firecrawl.Stop as e:
        note = {"credits": "Firecrawl: the free credits for this month are used up.",
                "rate": "Firecrawl: too many requests for now (the free limit is per network).",
                "key": "Firecrawl did not accept the key. Run: deepend key firecrawl",
                "down": "Firecrawl did not answer."}.get(e.reason, str(e))
        if not cands:
            return {"topic": topic, "sources": [], "note": note, "left_out": {}, "credits": client.credits}

    # Follow list pages one level: each free link they name counts as a mention.
    for c in sorted([c for c in cands.values() if c["kind"] == "list"], key=lambda c: -c["hits"])[:LISTS]:
        page = reader.page(c["url"])
        if page:
            for link in pages.outside_links(page)[:120]:
                if pages.is_video(link) or not pages.SKIP_PATH.search(link):
                    add(link, "", "mentions")
    # The project's own site: its name is a topic word (langchain.com, docs.langchain.com).
    official = {_label(c["host"]) for c in cands.values() if _label(c["host"]) in words}
    found = []
    for c in cands.values():
        if c["kind"] == "list":
            continue
        if _is_copy(c, official):
            left_out["copy"].add(c["host"])
            continue
        c["score"] = _score(c, words) + (5 if _label(c["host"]) in official else 0)
        found.append(c)
    found.sort(key=lambda c: -c["score"])

    # Check the best sources: what kind of page, and about how many lesson pages. Saved for the build.
    out = []
    for c in found[:CHECK]:
        if c["kind"] != "video":
            page = reader.page(c["url"])
            if page is None:
                continue
            kind = pages.classify(page, c["url"])
            if kind == "list":
                continue
            if c["kind"] != "docs" and SIGNIN_WORDS.search(page.get("markdown", "")[:4000]):
                left_out["signin"].add(c["host"])
                continue
            c["title"] = c["title"] or pages.lesson_title(page)
            c["site"] = pages.site_title(page)
            links = pages.lesson_links(page, c["url"])
            root = c["url"].split(c["host"], 1)[-1] in ("", "/")
            if c["kind"] == "docs" and (len(links) < 20 or root):   # the side menu: the site map lists it (0 credits)
                known = set(links)
                more = [u for u in pages.sitemap_links(c["url"], pages.prefix_of(c["url"]), reader.fetch)
                        if u not in known]
                links = pages.focus(links + more, c["url"], words + pages.site_words(c["url"]), force=root)
            c["pages"] = 1 + len(links) if (kind == "outline" or len(links) >= pages.OUTLINE_MIN) else 1
            if kind == "lesson" and pages.words(page.get("markdown", "")) < pages.LESSON_MIN_WORDS:
                continue
        else:
            c["pages"] = 0
        out.append(c)
    for i, c in enumerate(out, 1):
        c["n"] = i
    result = {"topic": topic, "sources": out, "note": note or reader.note, "credits": client.credits,
              "mode": client.mode, "left_out": {k: sorted(v) for k, v in left_out.items() if v}}
    f = _file(topic)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def describe(c: dict) -> str:
    what = {"video": "video series" if "list=" in c["url"] else "video", "docs": "docs",
            "tutorial": "tutorial"}.get(c["kind"], c["kind"])
    n = c.get("pages", 1)
    size = "" if c["kind"] == "video" else (", 1 page" if n <= 1 else f", about {n} pages" if n <= pages.MAX_PAGES
                                            else f", {n} pages (deepend reads the first {pages.MAX_PAGES})")
    title = re.split(r"\s+[|–—·]\s+", c.get("title") or "")[0].strip() or c["host"]
    return f"{title} ({c['host']}): {what}{size}, free"


def report(result: dict) -> list[str]:
    lines = [f'Free sources for "{result["topic"]}":']
    for c in result["sources"]:
        lines.append(f"  {c['n']}. {describe(c)}")
    if not result["sources"]:
        lines.append("  None found.")
    lo = result.get("left_out") or {}
    why = {"paid": "paid", "signin": "needs a sign-in", "reference": "API reference, not lessons",
           "copy": "a copy of the official docs, often old", "home": "a home page, not lessons",
           "code": "the project's source code, not lessons"}
    for k, label in why.items():
        if lo.get(k):
            lines.append(f"Left out ({label}): {', '.join(lo[k][:5])}" + (" ..." if len(lo[k]) > 5 else ""))
    if result.get("note"):
        lines.append(result["note"])
    if result.get("credits"):
        lines.append(f"Firecrawl credits used: about {result['credits']} ({result.get('mode', '')}). "
                     "The checked pages are saved, so the build reads them again for 0 credits.")
    if result["sources"]:
        lines.append(f'Next: deepend topic "{result["topic"]}" --pick 1,2 (the numbers of the sources to use)')
    else:
        lines.append("Next: give deepend a link instead: deepend add <link>")
    return lines


def picked(topic: str, picks: str) -> tuple[list[str], dict]:
    data = json.loads(_file(topic).read_text(encoding="utf-8")) if _file(topic).exists() else None
    if not data:
        raise SystemExit(f'Run deepend topic "{topic}" first, without --pick, to find the sources.')
    by_n = {c["n"]: c for c in data["sources"]}
    try:
        nums = [int(x) for x in re.split(r"[,\s]+", picks.strip()) if x]
    except ValueError:
        raise SystemExit("--pick takes numbers from the list, for example --pick 1,3")
    bad = [n for n in nums if n not in by_n]
    if bad or not nums:
        raise SystemExit(f"--pick: no source number {', '.join(map(str, bad)) or '(none)'}. "
                         f"The list has 1 to {len(by_n)}.")
    urls = [by_n[n]["url"] for n in nums]
    return urls, {by_n[n]["url"]: (by_n[n].get("site") or by_n[n].get("title") or by_n[n]["host"]) for n in nums}
