"""Ingest adapters. Each adapter returns a normalized course dict (schema deepend.course/1)."""
from __future__ import annotations

import time

from ..store import course_dir, slugify, write_json

SCHEMA = "deepend.course/1"


def new_course(title: str, source: str, url: str = "", source_id: str = "") -> dict:
    return {
        "schema": SCHEMA,
        "slug": slugify(title),
        "title": title,
        "source": source,
        "source_id": str(source_id),
        "url": url,
        "ingested_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "chapters": [],
    }


def finalize(course: dict) -> dict:
    """Give every lecture a stable short id (L001...) and an order index."""
    n = 0
    for ch in course["chapters"]:
        ch["lectures"] = [l for l in ch["lectures"] if l is not None]
        for lec in ch["lectures"]:
            n += 1
            lec["id"] = f"L{n:03d}"
            lec["index"] = n
            lec.setdefault("segments", [])
            lec.setdefault("caption_source", "none" if not lec["segments"] else "unknown")
            lec.setdefault("duration", (lec["segments"][-1]["end"] if lec["segments"] else 0))
            lec.setdefault("resources", [])
    course["chapters"] = [c for c in course["chapters"] if c["lectures"]]
    return course


def save_course(root, course: dict, slug: str | None = None) -> str:
    if slug:
        course["slug"] = slug
    path = course_dir(root, course["slug"]) / "course.json"
    write_json(path, course)
    return course["slug"]


def stats(course: dict) -> dict:
    lectures = [l for c in course["chapters"] for l in c["lectures"]]
    words = sum(len(s["text"].split()) for l in lectures for s in l["segments"])
    with_text = sum(1 for l in lectures if l["segments"])
    auto = sum(1 for l in lectures if l.get("caption_source") == "auto")
    return {"chapters": len(course["chapters"]), "lectures": len(lectures),
            "lectures_with_text": with_text, "auto_captioned": auto, "words": words}
