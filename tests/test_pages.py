"""Free public pages, topic mode, the Firecrawl key, and the new file types. No network: fakes only."""
import json
import os
import threading
import urllib.parse
import urllib.request

import pytest

from deepend import cli, firecrawl, keys, keypage, topic
from deepend.ingest import local, pages
from deepend.ingest.text import clean_markdown

LONG = " ".join(["Retrieval puts your own documents in front of the model before it answers."] * 12)


def page_md(title, extra=""):
    return f"# {title}\n\n{title}: {LONG}\n\n```python\nfrom langchain import x\nprint(x)\n```\n\nEdit this page\n{extra}"


class FakeFirecrawl:
    """Answers /v2/scrape from a dict of pages and /v2/search from a dict of queries."""

    def __init__(self, site, search=None, fail_after=None, status=402):
        self.site, self.search, self.calls = site, search or {}, []
        self.fail_after, self.status = fail_after, status

    def __call__(self, url, body, headers, timeout=90):
        self.calls.append((url, body, headers))
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            return self.status, {"error": "stop"}
        if url.endswith("/v2/search"):
            q = body["query"]
            rows = next((v for k, v in self.search.items() if k in q), [])
            return 200, {"success": True, "data": {"web": rows}}
        p = self.site.get(body["url"])
        if p is None:
            return 200, {"success": False, "error": "not found"}
        return 200, {"success": True, "data": {"markdown": p["markdown"], "links": p.get("links", []),
                                               "metadata": {"title": p["title"], "sourceURL": body["url"],
                                                            "statusCode": 200}}}


DOCS = "https://docs.example.dev/learn/"
SITE = {
    DOCS: {"title": "Learn | Example", "markdown": page_md("Learn"),
           "links": [DOCS + f"part-{i}" for i in range(1, 8)] + [DOCS + "part-1",
                     "https://docs.example.dev/learn/api-reference/x", "https://docs.example.dev/blog/news",
                     "https://other.site/x", DOCS + "logo.png"]},
    **{DOCS + f"part-{i}": {"title": f"Part {i} | Example", "markdown": page_md(f"Part {i}")} for i in range(1, 8)},
}
SITE[DOCS + "part-7"]["markdown"] = SITE[DOCS + "part-6"]["markdown"]      # the same text twice: kept once


def reader(fake, tmp_path, fetch=None):
    return pages.Reader(client=firecrawl.Client(post=fake, key=""), fetch=fetch, cache=tmp_path / "cache")


def test_clean_markdown_keeps_code_and_drops_furniture():
    md = "# T\n\nOn this page\n\nText ![img](a.png) here [](x)\n\n```\n  Edit this page\n```\n\nWas this page helpful?\n"
    out = clean_markdown(md)
    assert "On this page" not in out and "helpful" not in out and "img" not in out
    assert "```\n  Edit this page\n```" in out      # inside code: exact


def test_classify_and_links():
    first = {"url": DOCS, **SITE[DOCS]}
    assert pages.classify(first, DOCS) == "outline"
    links = pages.lesson_links(first, DOCS)
    assert links == [DOCS + f"part-{i}" for i in range(1, 8)]            # page order, no repeats, no api/blog/png
    lst = {"url": "https://blog.x/best", "links": [f"https://site{i}.org/a" for i in range(10)]}
    assert pages.classify(lst, "https://blog.x/best") == "list"
    assert pages.classify({"url": DOCS + "part-1", "links": []}, DOCS + "part-1") == "lesson"


def test_ingest_outline_reads_pages_in_order_and_saves_them(tmp_path):
    fake = FakeFirecrawl(SITE)
    r = reader(fake, tmp_path)
    course = pages.ingest([DOCS], reader=r)
    lessons = [l for ch in course["chapters"] for l in ch["lectures"]]
    assert [l["title"] for l in lessons] == ["Learn"] + [f"Part {i}" for i in range(1, 7)]   # part 7 repeats part 6
    assert lessons[0]["id"] == "L001" and lessons[0]["url"] == DOCS
    assert any("```python" in s["text"] for s in lessons[1]["segments"])
    assert course["title"] == "Example" and course["sources"][0]["kind"] == "outline"
    assert "Edit this page" not in json.dumps(course)
    assert "8 with Firecrawl" in course["reader"] and "credits used: about 8" in course["reader"]
    # a second run reads the saved pages: no Firecrawl calls
    n = len(fake.calls)
    r2 = reader(fake, tmp_path)
    pages.ingest([DOCS], reader=r2)
    assert len(fake.calls) == n and r2.counts["cached"] == 8


def test_page_limit_and_budget(tmp_path):
    course = pages.ingest([DOCS], reader=reader(FakeFirecrawl(SITE), tmp_path), max_pages=3)
    assert sum(len(c["lectures"]) for c in course["chapters"]) == 3
    assert course["sources"][0]["left_out"] >= 4
    assert pages.budgets(3, 60) == [30, 15, 15] and pages.budgets(1, 60) == [60]


def test_firecrawl_stops_and_markitdown_reads_the_rest(tmp_path):
    pytest.importorskip("markitdown")
    html = {DOCS + f"part-{i}": f"<html><head><title>Part {i} | Example</title></head><body><nav>menu</nav>"
                                f"<main><h1>Part {i}</h1><p>{LONG}</p><pre><code>x = {i}</code></pre></main></body></html>"
            for i in range(1, 8)}

    def fetch(url, timeout=30):
        if url not in html:
            raise OSError("404")
        return html[url].encode(), "text/html; charset=utf-8", url

    fake = FakeFirecrawl(SITE, fail_after=3)          # the 4th call gets 402: credits used up
    r = reader(fake, tmp_path, fetch)
    course = pages.ingest([DOCS], reader=r)
    lessons = [l for ch in course["chapters"] for l in ch["lectures"]]
    assert len(lessons) == 8                           # part 7 has its own text in the HTML
    assert r.counts["firecrawl"] == 3 and r.counts["markitdown"] == 5
    assert "credits for this month are used up" in course["reader"]
    assert "menu" not in json.dumps(lessons[-1]["segments"])      # nav removed before MarkItDown
    assert len(fake.calls) == 4                        # after the stop, no more Firecrawl calls


def test_key_and_self_hosted_server_reach_firecrawl(tmp_path, monkeypatch):
    fake = FakeFirecrawl(SITE)
    c = firecrawl.Client(post=fake, key="fc-abcdefghijklmnopqrstu")
    c.scrape(DOCS)
    assert fake.calls[0][2]["Authorization"] == "Bearer fc-abcdefghijklmnopqrstu" and c.mode == "free account"
    monkeypatch.setenv("FIRECRAWL_API_URL", "http://localhost:3002/")
    c2 = firecrawl.Client(post=fake, key="")
    c2.scrape(DOCS)
    assert fake.calls[1][0] == "http://localhost:3002/v2/scrape" and c2.mode == "self-hosted"
    assert "Authorization" not in fake.calls[1][2]


def test_keys_file_is_private_and_env_wins(monkeypatch):
    keys.put("firecrawl", "fc-abcdefghijklmnopqrstu")
    assert keys.get("firecrawl") == "fc-abcdefghijklmnopqrstu" and keys.source("firecrawl") == "file"
    if os.name == "posix":
        assert (os.stat(keys.path()).st_mode & 0o777) == 0o600
    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-fromtheenvironment000")
    assert keys.get("firecrawl") == "fc-fromtheenvironment000" and keys.source("firecrawl") == "env"
    assert keys.remove("firecrawl") and not keys.remove("firecrawl")
    assert not keys.looks_valid("firecrawl", "sk-123") and keys.looks_valid("firecrawl", "fc-" + "a" * 20)


def test_key_page_saves_the_key_without_printing_it(monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(keypage.webbrowser, "open", lambda u: opened.append(u))
    result = {}
    t = threading.Thread(target=lambda: result.setdefault("ok", keypage.run("firecrawl", timeout=10)))
    t.start()
    for _ in range(100):
        if opened:
            break
        threading.Event().wait(0.05)
    url = opened[0]
    base, query = url.split("/?")
    assert "Firecrawl" in urllib.request.urlopen(url).read().decode()
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(base + "/?t=wrong")
    bad = urllib.parse.urlencode({"key": "not-a-key"}).encode()
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(urllib.request.Request(f"{base}/save?{query}", data=bad))
    good = urllib.parse.urlencode({"key": "fc-thisisatestkey12345"}).encode()
    assert "Saved" in urllib.request.urlopen(urllib.request.Request(f"{base}/save?{query}", data=good)).read().decode()
    t.join(5)
    assert result["ok"] and keys.get("firecrawl") == "fc-thisisatestkey12345"
    assert "fc-thisisatestkey12345" not in capsys.readouterr().out


SEARCH = {
    "official documentation": [{"url": DOCS, "title": "Learn | Example"},
                               {"url": "https://www.udemy.com/course/example-x/", "title": "Example course"}],
    "tutorial for beginners": [{"url": "https://www.youtube.com/playlist?list=PL123", "title": "Example full course"},
                               {"url": "https://www.reddit.com/r/x", "title": "where to start"}],
    "free course": [{"url": "https://blog.example.org/best-example-resources", "title": "10 best free resources"}],
    "best free resources": [{"url": "https://blog.example.org/best-example-resources", "title": "10 best free resources"}],
}
LIST_PAGE = {"title": "10 best free resources", "markdown": "links",
             "links": [DOCS, "https://www.coursera.org/learn/example", "https://tutorial.example.org/start"]
             + [f"https://x{i}.org/" for i in range(8)]}
TUTORIAL = {"title": "Start | Example Tutorial", "markdown": page_md("Start")}


def test_topic_finds_free_sources_and_builds_from_the_picks(tmp_path, monkeypatch):
    site = {**SITE, "https://blog.example.org/best-example-resources": LIST_PAGE,
            "https://tutorial.example.org/start": TUTORIAL}
    fake = FakeFirecrawl(site, SEARCH)
    client = firecrawl.Client(post=fake, key="")
    r = pages.Reader(client=client, cache=tmp_path / "cache")
    res = topic.find("example", client=client, reader=r)
    urls = [c["url"] for c in res["sources"]]
    assert urls[0] == DOCS                                          # official docs, named by search and a list
    assert "https://www.youtube.com/playlist?list=PL123" in urls
    assert "https://tutorial.example.org/start" in urls             # found through the list page
    assert not any("udemy" in u or "coursera" in u or "reddit" in u for u in urls)
    assert "udemy.com" in res["left_out"]["paid"] and "coursera.org" in res["left_out"]["paid"]
    text = "\n".join(topic.report(res))
    assert "about 8 pages" in text and "free" in text and 'deepend topic "example" --pick' in text
    # build: the picked sources become one course; pages checked in step 1 cost nothing again
    n = len(fake.calls)
    picks, labels = topic.picked("example", "1,3")
    assert picks[0] == DOCS and labels[DOCS] == "Example"
    with pytest.raises(SystemExit):
        topic.picked("example", "9")
    course = pages.ingest(picks, title="Example (free sources)", labels=labels,
                          reader=pages.Reader(client=client, cache=tmp_path / "cache"),
                          video=lambda u: {"title": "vids", "chapters": [{"title": "v", "lectures": [
                              {"title": "Video 1", "segments": [{"start": 0, "end": 5, "text": "hi"}]}]}]})
    assert len(course["sources"]) == 2 and course["chapters"][0]["title"] == "Example"
    assert len(fake.calls) - n == 7          # only the pages not checked before (part 1 to 7)


def test_topic_without_firecrawl_says_what_to_do(tmp_path):
    client = firecrawl.Client(post=FakeFirecrawl({}, fail_after=0, status=429), key="")
    res = topic.find("example", client=client, reader=pages.Reader(client=client, cache=tmp_path / "c"))
    assert res["sources"] == [] and "too many requests" in res["note"]
    assert "deepend add <link>" in "\n".join(topic.report(res))


def test_detect_and_hint():
    assert cli._detect("https://docs.langchain.com/oss/python/langchain/overview") == "pages"
    assert cli._detect("https://www.youtube.com/watch?v=abc") == "youtube"
    assert cli._detect("https://youtu.be/abc") == "youtube"
    assert cli._detect("https://m.youtube.com/playlist?list=x") == "youtube"
    assert cli._detect("https://vimeo.com/123") == "youtube"
    # only the host counts: a video domain in the path, the query, or a longer host name is a plain page
    assert cli._detect("https://example.com/?next=youtube.com") == "pages"
    assert cli._detect("https://example.com/youtu.be/abc") == "pages"
    assert cli._detect("https://notyoutube.com/watch") == "pages"
    assert cli._detect("https://notvimeo.com/123") == "pages"
    assert cli._hint("https://docs.langchain.com/") == "langchain"
    assert cli._hint("https://docs.example.dev/learn/rag") == "rag"


def test_add_link_builds_a_course(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPEND_BACKEND", "mock")
    fake = FakeFirecrawl(SITE)
    monkeypatch.setattr(firecrawl, "_post", fake)
    home = tmp_path / "ws"
    cli.main(["--home", str(home), "add", DOCS, "--no-prepare", "--max-pages", "4"])
    course = json.loads(next(home.rglob("course.json")).read_text())
    assert course["source"] == "pages" and sum(len(c["lectures"]) for c in course["chapters"]) == 4


def test_folder_reads_markdown_code_and_html(tmp_path):
    pytest.importorskip("markitdown")
    d = tmp_path / "course"
    d.mkdir()
    (d / "01 - Intro.md").write_text("# Intro\n\nSome text.\n\n```python\n    indented = True\n```\n")
    (d / "02 - Notes.html").write_text(f"<html><body><h1>Notes</h1><p>{LONG}</p></body></html>")
    (d / "03 - Bad.pdf").write_bytes(b"not really a pdf")
    c = local.ingest(d)
    lessons = c["chapters"][0]["lectures"]
    assert [l["title"] for l in lessons][:2] == ["Intro", "Notes"]
    assert any("    indented = True" in s["text"] for s in lessons[0]["segments"])
    assert "Retrieval" in lessons[1]["segments"][-1]["text"]


def test_topic_ranks_the_official_docs_first_and_leaves_out_copies(tmp_path):
    official = "https://docs.langchain.com/oss/python/langchain/overview"
    copy = "https://langchain-doc.readthedocs.io/en/latest/"
    mirror = "https://langchain-5e9cc07a.mintlify.app/quickstart"
    big = {"title": "x", "markdown": page_md("Docs"), "links": []}
    site = {official: {"title": "Overview - Docs by LangChain", "markdown": page_md("Overview"), "links": []},
            copy: {"title": "Welcome to LangChain", "markdown": page_md("Welcome"), "links": []},
            mirror: big,
            "https://academy.langchain.com/courses/intro": {"title": "Intro", "markdown": "Enroll for free"},
            "https://www.freecodecamp.org/news/langchain-course/": {"title": "LangChain course | freeCodeCamp",
                                                                   "markdown": page_md("Course")}}
    search = {"official documentation": [{"url": copy, "title": "Welcome to LangChain"},
                                         {"url": official, "title": "Overview - Docs by LangChain"},
                                         {"url": "https://reference.langchain.com/python/", "title": "Reference"},
                                         {"url": mirror, "title": "Quickstart - Docs by LangChain"}],
              "tutorial for beginners": [{"url": "https://www.langchain.com/", "title": "LangChain platform"},
                                         {"url": "https://www.freecodecamp.org/news/langchain-course/",
                                          "title": "LangChain course"}],
              "free course": [{"url": "https://academy.langchain.com/courses/intro", "title": "LangChain Academy"}],
              "video youtube": [{"url": "https://www.youtube.com/playlist?list=PLlc", "title": "LangChain full course"}]}
    client = firecrawl.Client(post=FakeFirecrawl(site, search), key="")
    res = topic.find("langchain", client=client, reader=pages.Reader(client=client, cache=tmp_path / "c"))
    urls = [c["url"] for c in res["sources"]]
    assert urls[0] == official
    assert "https://www.youtube.com/playlist?list=PLlc" in urls
    assert not any(h in u for u in urls for h in ("readthedocs", "mintlify", "reference.", "academy.",
                                                  "www.langchain.com/"))
    lo = res["left_out"]
    assert "langchain-doc.readthedocs.io" in lo["copy"] and "reference.langchain.com" in lo["reference"]
    assert "langchain.com" in lo["home"] and "academy.langchain.com" in lo["signin"]
    assert "often old" in "\n".join(topic.report(res))


def test_sitemap_adds_the_pages_of_the_side_menu(tmp_path):
    start = "https://docs.ex.dev/learn/intro"
    site = {start: {"title": "Intro | Ex", "markdown": page_md("Intro"), "links": ["/learn/a"]},
            "https://docs.ex.dev/learn/a": {"title": "A | Ex", "markdown": page_md("A")},
            **{f"https://docs.ex.dev/learn/s{i}": {"title": f"S{i} | Ex", "markdown": page_md(f"S{i}")} for i in range(6)}}
    xml = "<urlset>" + "".join(f"<url><loc>https://docs.ex.dev/learn/s{i}</loc></url>" for i in range(6)) + \
          "<url><loc>https://docs.ex.dev/blog/x</loc></url><url><loc>https://docs.ex.dev/learn/a</loc></url></urlset>"

    def fetch(url, timeout=30):
        if url.endswith("/sitemap.xml"):
            return xml.encode(), "application/xml", url
        raise OSError("404")
    r = pages.Reader(client=firecrawl.Client(post=FakeFirecrawl(site), key=""), fetch=fetch, cache=tmp_path / "c")
    course = pages.ingest([start], reader=r)
    titles = [l["title"] for ch in course["chapters"] for l in ch["lectures"]]
    assert titles == ["Intro", "A"] + [f"S{i}" for i in range(6)]       # page order first, then the site map


def test_focus_narrows_a_big_site_to_the_topic_and_one_language():
    base = "https://docs.langchain.com"
    urls = ([f"{base}/langsmith/p{i}" for i in range(200)] + [f"{base}/oss/javascript/langchain/p{i}" for i in range(60)]
            + [f"{base}/oss/python/langchain/p{i}" for i in range(60)] + [f"{base}/oss/python/langchain/quickstart"])
    out = pages.focus(urls, base + "/", ["langchain"])
    assert out[0].endswith("/python/langchain/quickstart") and len(out) == 61
    assert all("/python/langchain/" in u for u in out)
    js = pages.focus(urls, base + "/oss/javascript/langchain/overview", ["langchain"])
    assert all("/javascript/" in u for u in js)
    assert pages.focus(urls[:50], base + "/") == urls[:50]                # small sites stay as they are


def test_one_failed_page_does_not_switch_firecrawl_off(tmp_path):
    calls = []

    def post(url, body, headers, timeout=90):
        calls.append(body.get("url"))
        if body.get("url", "").endswith("part-2"):
            return 500, {"error": "timeout"}
        return FakeFirecrawl(SITE)(url, body, headers)
    c = firecrawl.Client(post=post, key="")
    assert c.scrape(DOCS + "part-2") is None and not c.stopped
    assert c.scrape(DOCS + "part-3")["title"].startswith("Part 3")
    c2 = firecrawl.Client(post=lambda *a, **k: (0, {"error": "no network"}), key="")
    assert c2.scrape(DOCS) is None
    with pytest.raises(firecrawl.Stop):
        c2.scrape(DOCS)
    assert c2.stopped == "down"


def test_topic_leaves_out_the_project_source_code():
    topic._WORDS[:] = ["langchain"]
    assert topic._blocked("https://github.com/langchain-ai/langchain") == "code"
    assert topic._blocked("https://github.com/someone/langchain-tutorials") == ""
    assert topic._blocked("https://github.com/langchain-ai/langchain/tree/master/docs") == ""


def test_home_page_start_uses_the_site_map_for_the_topic(tmp_path):
    base = "https://docs.langchain.com"
    home = {"title": "Home - Docs by LangChain", "markdown": page_md("Home"),
            "links": [f"{base}/langsmith/p{i}" for i in range(12)] + [f"{base}/llms.txt", f"{base}/_llms/x"]}
    py = [f"{base}/oss/python/langchain/{n}" for n in ("models", "agents", "quickstart", "tools", "rag", "memory")]
    js = [f"{base}/oss/javascript/langchain/{n}" for n in ("models", "agents", "quickstart")]
    site = {base + "/": home, **{u: {"title": u.rsplit("/", 1)[-1].title() + " - Docs by LangChain",
                                   "markdown": page_md(u)} for u in py + js}}
    xml = "<urlset>" + "".join(f"<loc>{u}</loc>" for u in [f"{base}/langsmith/p{i}" for i in range(40)] + js + py) + "</urlset>"

    def fetch(url, timeout=30):
        if url.endswith("/sitemap.xml"):
            return xml.encode(), "application/xml", url
        raise OSError("404")
    r = pages.Reader(client=firecrawl.Client(post=FakeFirecrawl(site), key=""), fetch=fetch, cache=tmp_path / "c")
    course = pages.ingest([base + "/"], reader=r, max_pages=10, focus_words=["langchain"])
    urls = [l["url"] for ch in course["chapters"] for l in ch["lectures"]]
    assert urls[0].endswith("/python/langchain/quickstart")                     # teaching page first
    assert all("/oss/python/langchain/" in u for u in urls) and len(urls) == 6   # no home, no LangSmith, no JS


def test_a_video_series_gets_the_same_share_as_a_web_source(tmp_path):
    vids = {"title": "series", "chapters": [{"title": "s", "lectures": [
        {"title": f"V{i}", "segments": [{"start": 0, "end": 5, "text": "hi"}]} for i in range(30)]}]}
    course = pages.ingest([DOCS, "https://www.youtube.com/playlist?list=PL1"], max_pages=10,
                          reader=reader(FakeFirecrawl(SITE), tmp_path), video=lambda u: vids)
    assert course["sources"][1]["lessons"] == 5 and len(course["chapters"][1]["lectures"]) == 5


def test_focus_puts_main_teaching_pages_first():
    b = "https://docs.langchain.com/oss/python/langchain/"
    urls = [b + "frontend/generative-ui-overview", b + "frontend/integrations/overview", b + "agents", b + "overview",
            b + "quickstart", "https://docs.langchain.com/langsmith/langchain-runnable", b + "middleware/overview"]
    out = pages.focus(urls, "https://docs.langchain.com/", ["langchain"], force=True)
    assert out[:3] == [b + "quickstart", b + "overview", b + "agents"]
    assert "https://docs.langchain.com/langsmith/langchain-runnable" not in out
    assert out.index(b + "middleware/overview") < out.index(b + "frontend/integrations/overview")


def test_clean_markdown_removes_docs_site_buttons():
    md = ("Build the agent\n\nCopiedCopy prompt\n\n## [Navigate to header: Install dependencies]"
          "(https://docs.x.com/q#install) Install dependencies\n\nCopy\n\n```bash\npip install x\n```\n")
    out = clean_markdown(md)
    assert "Copied" not in out and "Navigate" not in out and "## Install dependencies" in out
    assert "```bash\npip install x\n```" in out
