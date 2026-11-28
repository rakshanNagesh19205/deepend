"""Read free public web pages (docs, tutorials, guides) into a course. No browser and no sign-in.

Readers, in order:
1. Firecrawl, from deepend's own code (see deepend/firecrawl.py). Zero Claude tokens.
2. MarkItDown (Microsoft, MIT), when Firecrawl stops: plain HTML pages. Pages that build their text with
   JavaScript can come back empty with this reader.
Every page is saved in ~/.deepend/pages/, so a second run reads it again for 0 credits.

A link is one of 3 kinds:
- lesson:  a page that teaches. It becomes one lesson.
- outline: a page with many links to pages under the same path (a docs section, a tutorial index).
           deepend reads the linked pages in the order of the page, up to the page limit.
- list:    a page that mostly links to other sites ("the best free resources for X"). deepend does not read
           it as a lesson; topic mode uses its links as sources (one level only).
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .. import firecrawl
from ..store import state_dir
from . import finalize, new_course
from .text import clean_markdown, drop_repeated_blocks, text_segments, words

MAX_PAGES = 60
OUTLINE_MIN = 5         # same-path links that make a page an outline
LIST_MIN = 8            # links to other sites that make a page a list
LESSON_MIN_WORDS = 60   # shorter pages are menus or stubs
SKIP_PATH = re.compile(r"/(api[-_]?reference|reference/api|api-docs|changelog|release[-_]?notes|releases|blog|news|"
                       r"pricing|careers|jobs|legal|privacy|terms|cookie|login|signin|sign-in|signup|sign-up|"
                       r"tag|tags|category|author|search|contact|community|sponsors?|_llms)(/|$)", re.I)
SKIP_EXT = re.compile(r"\.(png|jpe?g|gif|svg|webp|ico|css|js|xml|json|txt|zip|gz|tar|mp4|mp3|woff2?)$", re.I)
VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com")


# ---------- URLs ----------

def norm(url: str) -> str:
    u = urllib.parse.urlsplit(url.strip())
    path = re.sub(r"/index\.html?$", "/", u.path or "/")
    return urllib.parse.urlunsplit((u.scheme.lower() or "https", u.netloc.lower(), path, u.query, ""))


def host(url: str) -> str:
    h = urllib.parse.urlsplit(url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def prefix_of(url: str) -> str:
    """The path that lesson links must be under: the folder of the start page."""
    path = urllib.parse.urlsplit(url).path or "/"
    return path if path.endswith("/") else path.rsplit("/", 1)[0] + "/"


def is_video(url: str) -> bool:
    return any(h in host(url) for h in VIDEO_HOSTS)


def _same_site(a: str, b: str) -> bool:
    return host(a) == host(b)


def lesson_links(page: dict, start: str, prefix: str | None = None) -> list[str]:
    """Links to pages under the start path, in the order of the page, without repeats."""
    prefix = prefix or prefix_of(start)
    out, seen = [], {norm(start)}
    for link in page.get("links") or []:
        url = norm(urllib.parse.urljoin(page.get("url") or start, link))
        path = urllib.parse.urlsplit(url).path
        if (not url.startswith("http") or not _same_site(url, start) or not path.startswith(prefix)
                or SKIP_PATH.search(path) or SKIP_EXT.search(path) or url in seen):
            continue
        seen.add(url)
        out.append(url)
    return out


def outside_links(page: dict) -> list[str]:
    base = page.get("url") or ""
    out, seen = [], set()
    for link in page.get("links") or []:
        url = norm(urllib.parse.urljoin(base, link))
        if url.startswith("http") and not _same_site(url, base) and url not in seen \
                and not SKIP_EXT.search(urllib.parse.urlsplit(url).path):
            seen.add(url)
            out.append(url)
    return out


def classify(page: dict, start: str, prefix: str | None = None) -> str:
    inside, outside = len(lesson_links(page, start, prefix)), len(outside_links(page))
    if outside >= LIST_MIN and outside > 2 * inside:
        return "list"
    if inside >= OUTLINE_MIN:
        return "outline"
    return "lesson"


def site_title(page: dict) -> str:
    """'Build a RAG app | LangChain' -> 'LangChain' (the site), else the host."""
    t = (page.get("title") or "").strip()
    parts = re.split(r"\s+[|–—·-]\s+", t)
    return parts[-1].strip() if len(parts) > 1 and len(parts[-1]) <= 40 else host(page.get("url") or "")


def lesson_title(page: dict) -> str:
    t = (page.get("title") or "").strip()
    parts = re.split(r"\s+[|–—·]\s+", t)
    t = parts[0].strip() if parts and parts[0].strip() else t
    if not t:
        m = re.search(r"^#\s+(.+)$", page.get("markdown") or "", re.M)
        t = m.group(1).strip() if m else urllib.parse.urlsplit(page.get("url") or "").path.strip("/").split("/")[-1]
    return t[:120] or "Lesson"


# ---------- the backup reader ----------

def _get(url: str, timeout: float = 30) -> tuple[bytes, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (deepend; +https://github.com/"
                                                             "rakshanNagesh19205/deepend)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", ""), r.geturl()


def markitdown_page(url: str, fetch=None) -> dict | None:
    """Plain fetch plus MarkItDown. Keeps the main part of the page (main or article), not menus."""
    fetch = fetch or _get
    try:
        body, ctype, final = fetch(url)
    except Exception:  # noqa: BLE001  (any network error: the page is skipped and counted)
        return None
    try:
        from markitdown import MarkItDown, StreamInfo
    except ImportError:
        MarkItDown = None
    if "html" not in ctype and not body.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        if MarkItDown is None:
            return None
        ext = Path(urllib.parse.urlsplit(final).path).suffix or ".pdf"
        r = MarkItDown(enable_plugins=False).convert_stream(io.BytesIO(body), stream_info=StreamInfo(extension=ext))
        return {"url": final, "title": r.title or "", "markdown": r.markdown or "", "links": [], "reader": "markitdown"}
    html = body.decode("utf-8", "replace")
    links, title, main_html = _html_parts(html)
    if MarkItDown is not None:
        r = MarkItDown(enable_plugins=False).convert_stream(
            io.BytesIO(main_html.encode()), stream_info=StreamInfo(extension=".html", charset="utf-8"))
        md = r.markdown or ""
    else:
        md = _plain_text(main_html)
    return {"url": final, "title": title, "markdown": md, "links": links, "reader": "markitdown"}


def _html_parts(html: str) -> tuple[list[str], str, str]:
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        links = re.findall(r"""<a\s[^>]*href=["']([^"'#]+)""", html, re.I)
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        return links, (m.group(1).strip() if m else ""), html
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    links = [a.get("href") for a in soup.find_all("a", href=True) if not a.get("href").startswith(("#", "mailto:"))]
    for tag in soup(["script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "form", "button"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.find(attrs={"role": "main"}) or soup.body or soup
    return links, title, str(main)


def _plain_text(html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.S | re.I)
    text = re.sub(r"<pre[^>]*>(.*?)</pre>", lambda m: "\n```\n" + re.sub(r"<[^>]+>", "", m.group(1)) + "\n```\n",
                  text, flags=re.S | re.I)
    text = re.sub(r"</(p|div|h\d|li|tr)>|<br\s*/?>", "\n\n", text, flags=re.I)
    import html as _h
    return _h.unescape(re.sub(r"<[^>]+>", "", text))


# ---------- the reader ----------

class Reader:
    """Reads pages with Firecrawl first and MarkItDown as the backup. Counts what each reader did."""

    def __init__(self, client: firecrawl.Client | None = None, fetch=None, cache: Path | None = None,
                 use_firecrawl: bool = True):
        self.fc = client if client is not None else (firecrawl.Client() if use_firecrawl else None)
        self.fetch = fetch
        self.cache = cache or (state_dir() / "pages")
        self.counts = {"firecrawl": 0, "markitdown": 0, "cached": 0, "failed": 0}
        self.note = ""          # why Firecrawl stopped, for the learner

    def _cache_file(self, url: str) -> Path:
        return self.cache / (hashlib.sha1(norm(url).encode()).hexdigest()[:20] + ".json")

    def page(self, url: str) -> dict | None:
        f = self._cache_file(url)
        if f.exists():
            try:
                self.counts["cached"] += 1
                return json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                pass
        page = None
        if self.fc is not None and not self.fc.stopped:
            try:
                page = self.fc.scrape(url)
            except firecrawl.Stop as e:
                self.note = {"credits": "Firecrawl: the free credits for this month are used up.",
                             "rate": "Firecrawl: too many requests for now (the free limit is per network).",
                             "key": "Firecrawl did not accept the key. Run: deepend key firecrawl",
                             "down": "Firecrawl did not answer 2 times in a row."}.get(e.reason, str(e))
        if page and words(clean_markdown(page["markdown"])) < 20 and not page.get("links"):
            page = None
        if page is None:
            page = markitdown_page(url, self.fetch)
        if page is None:
            self.counts["failed"] += 1
            return None
        self.counts[page["reader"]] += 1
        page["fetched"] = time.strftime("%Y-%m-%d")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(page), encoding="utf-8")
        return page

    def summary(self) -> str:
        c = self.counts
        parts = [f"{c['firecrawl']} with Firecrawl", f"{c['markitdown']} with MarkItDown"]
        if c["cached"]:
            parts.append(f"{c['cached']} saved from an earlier run")
        line = "Pages read: " + ", ".join(parts) + (f"; {c['failed']} could not be read" if c["failed"] else "") + "."
        if self.fc is not None and self.fc.credits:
            line += f" Firecrawl credits used: about {self.fc.credits} ({self.fc.mode})."
        return line + (f"\n{self.note} The rest used MarkItDown." if self.note else "")


# Teaching pages, best first: a quickstart before an overview before a tutorial, and so on.
TEACH = [re.compile(p, re.I) for p in (r"quick-?start|get(ting)?-started|first-steps|install", r"overview|intro",
                                       r"tutorials?|walkthrough|learn|basics", r"concepts?|guides?|how-?to")]


def _teach_rank(path: str) -> int:
    last = path.rstrip("/").rsplit("/", 1)[-1]
    for i, rx in enumerate(TEACH):
        if rx.search(last):
            return i
    for i, rx in enumerate(TEACH):
        if rx.search(path):
            return len(TEACH) + i
    return 2 * len(TEACH)
OTHER_LANGS = re.compile(r"/(javascript|js|typescript|ts|java|go|golang|rust|csharp|dotnet|ruby|php|kotlin)(/|$)", re.I)


def focus(urls: list[str], start: str, words: list[str] | None = None, limit: int = MAX_PAGES,
          force: bool = False) -> list[str]:
    """A big site (many more pages than the limit): keep the part that matters, teaching pages first.
    1. Pages with a topic word in the path (docs.langchain.com: /oss/python/langchain/...).
    2. One programming language: the one in the start path, else Python when the site also has Python.
    3. Teaching pages (quickstart, tutorials, concepts, guides) first; the rest keep the site's order."""
    if len(urls) <= 2 * limit and not force:
        return urls
    words = [w.lower() for w in (words or []) if len(w) > 2]
    paths = {u: urllib.parse.urlsplit(u).path.lower() for u in urls}
    keep = [u for u in urls if any(w in paths[u].split("/") for w in words)]
    if len(keep) >= OUTLINE_MIN:
        urls = keep
    start_path = urllib.parse.urlsplit(start).path.lower()
    lang = OTHER_LANGS.search(start_path)
    if lang:
        same = [u for u in urls if f"/{lang.group(1)}/" in paths[u] + "/"]
    elif any("/python/" in paths[u] + "/" for u in urls):
        same = [u for u in urls if not OTHER_LANGS.search(paths[u])]
    else:
        same = urls
    if len(same) >= OUTLINE_MIN:
        urls = same
    # Main pages first (fewer path parts), teaching pages first among them; the site's order breaks ties.
    order = {u: i for i, u in enumerate(urls)}
    depth = {u: paths[u].strip("/").count("/") for u in urls}
    top = min(depth.values()) if depth else 0
    return sorted(urls, key=lambda u: (min(depth[u] - top, 2), _teach_rank(paths[u]), order[u]))


def sitemap_links(start: str, prefix: str, fetch=None) -> list[str]:
    """The site's sitemap.xml, filtered to the start path. 0 credits."""
    fetch = fetch or _get
    root = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(start))
    try:
        body, _, _ = fetch(root + "/sitemap.xml")
    except Exception:  # noqa: BLE001
        return []
    text = body.decode("utf-8", "replace")
    urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)
    if any(u.endswith(".xml") for u in urls) and len(urls) < 30:      # a sitemap index: read the sub-maps
        more = []
        for u in [u for u in urls if u.endswith(".xml")][:10]:
            try:
                more += re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", fetch(u)[0].decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                continue
        urls = more
    page = {"url": start, "links": urls}
    return lesson_links(page, start, prefix)


def site_words(url: str) -> list[str]:
    """docs.langchain.com -> ["langchain"]: the site's own name, for focus()."""
    parts = host(url).split(".")
    return [parts[-2]] if len(parts) >= 2 else []


def read_source(reader: Reader, start: str, max_pages: int, prefix: str | None = None,
                seen: set | None = None, focus_words: list[str] | None = None) -> dict:
    """One source (a start link) as one chapter. Returns {"title", "kind", "lectures", "skipped"}."""
    seen = seen if seen is not None else set()
    first = reader.page(start)
    if first is None:
        return {"title": host(start), "kind": "failed", "lectures": [], "skipped": 0, "url": start}
    kind = classify(first, start, prefix)
    out = {"title": site_title(first), "kind": kind, "lectures": [], "skipped": 0, "url": start}
    if kind == "list":
        out["links"] = outside_links(first)
        return out
    urls = [start] + lesson_links(first, start, prefix)
    root = urllib.parse.urlsplit(start).path in ("", "/")
    if root and max_pages > 1 and not prefix:
        # A site's home page links to products and menus, not lessons. Use the site map, narrowed to the topic,
        # one language, and teaching pages first. The home page itself is not a lesson.
        known = set()
        both = [u for u in urls[1:] + sitemap_links(start, "/", reader.fetch) if not (u in known or known.add(u))]
        picked = focus(both, start, (focus_words or []) + site_words(start), max_pages, force=True)
        if len(picked) >= OUTLINE_MIN:
            out["kind"] = "outline"
            urls = picked
    elif max_pages > 1 and len(urls) - 1 < min(max_pages, 20):
        # The main text of a docs page often links to only a few pages; the side menu has the rest. The site map
        # lists them all (0 credits). Pages from the page come first, in its order; the site map adds the rest.
        known = {norm(u) for u in urls}
        more = [u for u in sitemap_links(start, prefix or prefix_of(start), reader.fetch) if norm(u) not in known]
        more = focus(more, start, (focus_words or []) + site_words(start), max_pages)
        if kind == "outline" or len(more) >= OUTLINE_MIN:
            out["kind"] = "outline"
            urls += more
    if out["kind"] == "lesson":
        urls = [start]                            # one page that teaches: only that page
    hashes = set()
    for url in urls:
        if len(out["lectures"]) >= max_pages:
            out["skipped"] += 1
            continue
        if norm(url) in seen:
            continue
        seen.add(norm(url))
        page = first if url == start else reader.page(url)
        if page is None:
            continue
        md = clean_markdown(page["markdown"])
        h = hashlib.sha1(md.encode()).hexdigest()
        if words(md) < LESSON_MIN_WORDS or h in hashes:
            continue
        hashes.add(h)
        out["lectures"].append({"source_id": norm(page.get("url") or url), "title": lesson_title(page),
                                "url": page.get("url") or url, "caption_source": "article", "language": "",
                                "resources": [], "segments": text_segments(md)})
    return out


def budgets(n: int, total: int) -> list[int]:
    """Split the page limit: the first source (the main one) gets half, the others share the rest."""
    if n <= 1:
        return [total]
    first = max(1, total // 2)
    rest = max(1, (total - first) // (n - 1))
    return [first] + [rest] * (n - 1)


def ingest(sources: list[str], title: str | None = None, max_pages: int = MAX_PAGES, prefix: str | None = None,
           reader: Reader | None = None, video=None, labels: dict | None = None,
           focus_words: list[str] | None = None) -> dict:
    """One or more links into one course: one chapter for each source. `video(url)` reads a video source
    (YouTube and others) and returns a course dict; its chapters are added."""
    reader = reader or Reader()
    labels = labels or {}
    course = new_course(title or "Course", "pages", url=sources[0] if sources else "")
    course["time_links"] = None
    course["sources"] = []
    seen: set = set()
    left = max_pages
    for i, url in enumerate(sources):
        share = budgets(len(sources) - i, left)[0]
        if is_video(url) and video is not None:
            vc = video(url)
            n = 0
            for ch in vc.get("chapters", []):
                room = share - n                  # a video series gets the same share as a web source
                if room <= 0:
                    break
                ch = dict(ch, title=labels.get(url) or ch["title"], lectures=ch["lectures"][:room])
                course["chapters"].append(ch)
                n += len(ch["lectures"])
            left = max(0, left - n)
            course["sources"].append({"url": url, "title": labels.get(url) or vc.get("title", url),
                                      "kind": "video", "lessons": n})
            continue
        src = read_source(reader, url, share, prefix if len(sources) == 1 else None, seen, focus_words)
        course["sources"].append({"url": url, "title": labels.get(url) or src["title"], "kind": src["kind"],
                                  "lessons": len(src["lectures"]), "left_out": src["skipped"]})
        if src["kind"] == "list":
            course.setdefault("lists", []).append({"url": url, "links": src.get("links", [])[:80]})
            continue
        if src["lectures"]:
            course["chapters"].append({"title": labels.get(url) or src["title"], "lectures": src["lectures"]})
            left -= len(src["lectures"])
    if not title:
        names = [s["title"] for s in course["sources"] if s.get("lessons")]
        course["title"] = names[0] if len(names) == 1 else (" + ".join(names[:3]) or "Course")
        from ..store import slugify
        course["slug"] = slugify(course["title"])
    drop_repeated_blocks(course)
    course["reader"] = reader.summary()
    return finalize(course)
