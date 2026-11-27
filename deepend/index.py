"""Local keyword search (BM25) over corrected transcripts. No API key, no embeddings."""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

from .captions import fmt_ts
from .pipeline import load_digests, time_link
from .store import course_dir, iter_lectures, list_courses, read_json, write_json

_TOKEN = re.compile(r"[a-z0-9]+")
_MARK = re.compile(r"\[(?:(\d+):)?(\d{1,2}):(\d{2})\]")
STOP = set("the a an and or of to in on for is it this that with as be are was were you we i so if at by "
           "from just can will what how do does not but have has had your our they them then there here "
           "going gonna like okay ok right now let's lets".split())


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOP and len(t) > 1]


def _split_marked(text: str) -> list[tuple[float, str]]:
    parts, last_t, pos = [], 0.0, 0
    for m in _MARK.finditer(text):
        if m.start() > pos:
            parts.append((last_t, text[pos:m.start()]))
        last_t = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        pos = m.end()
    parts.append((last_t, text[pos:]))
    return [(t, s.strip()) for t, s in parts if s.strip()]


def build(root: Path, slug: str, window_words: int = 140) -> int:
    course = read_json(course_dir(root, slug) / "course.json")
    dg = load_digests(root, slug)
    chunks = []
    for ch, lec in iter_lectures(course):
        d = dg.get(lec["id"])
        if d and d.get("corrected"):
            pieces = _split_marked(d["corrected"])
        else:
            pieces = [(s["start"], s["text"]) for s in lec["segments"]]
        buf, start = [], None
        for t, txt in pieces:
            if start is None:
                start = t
            buf.append(txt)
            if sum(len(x.split()) for x in buf) >= window_words:
                chunks.append((lec, ch, start, " ".join(buf)))
                buf, start = [], None
        if buf:
            chunks.append((lec, ch, start or 0.0, " ".join(buf)))
        if d and d.get("summary"):
            chunks.append((lec, ch, 0.0, "SUMMARY: " + " ".join(d["summary"]) + " CONCEPTS: " +
                           ", ".join(c["name"] for c in d.get("concepts", []))))
    out = [{"lecture": lec["id"], "title": lec["title"], "chapter": ch["title"], "at": round(t, 1),
            "link": time_link(course, lec, t), "text": txt} for lec, ch, t, txt in chunks]
    write_json(course_dir(root, slug) / "index.json", {"course": slug, "title": course["title"], "chunks": out})
    return len(out)


_CACHE: dict[str, tuple[float, dict]] = {}


def _load(root: Path, slug: str) -> dict | None:
    p = course_dir(root, slug) / "index.json"
    if not p.exists():
        return None
    mt = p.stat().st_mtime
    hit = _CACHE.get(str(p))
    if hit and hit[0] == mt:
        return hit[1]
    data = read_json(p)
    docs = [Counter(tokens(c["title"] + " " + c["title"] + " " + c["text"])) for c in data["chunks"]]
    df = Counter(t for d in docs for t in d)
    data["_docs"], data["_df"] = docs, df
    data["_avg"] = (sum(sum(d.values()) for d in docs) / len(docs)) if docs else 1
    _CACHE[str(p)] = (mt, data)
    return data


def search(root: Path, query: str, course: str | None = None, k: int = 6) -> list[dict]:
    slugs = [course] if course else list_courses(root)
    q = tokens(query)
    results = []
    for slug in slugs:
        data = _load(root, slug)
        if not data or not q:
            continue
        n = len(data["_docs"])
        for c, d in zip(data["chunks"], data["_docs"]):
            dl = sum(d.values()) or 1
            score = 0.0
            for t in q:
                if t not in d:
                    continue
                idf = math.log(1 + (n - data["_df"][t] + 0.5) / (data["_df"][t] + 0.5))
                tf = d[t]
                score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * dl / data["_avg"]))
            if score > 0:
                results.append((score, slug, c))
    results.sort(key=lambda r: -r[0])
    return [{"course": s, "lecture": c["lecture"], "title": c["title"], "chapter": c["chapter"],
             "at": fmt_ts(c["at"]), "link": c["link"], "score": round(sc, 2), "text": c["text"]}
            for sc, s, c in results[:k]]
