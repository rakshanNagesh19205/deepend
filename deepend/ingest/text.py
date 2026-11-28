"""Text helpers for page and file sources: Markdown into segments, cleaning, and repeated blocks."""
from __future__ import annotations

import re

# Lines that docs sites put on every page. They carry no lesson content.
NOISE = re.compile(
    r"^\s*(?:\[?(?:edit this page|edit on github|view (?:page )?source|copy(?: page| code)?|on this page|"
    r"table of contents|skip to (?:main )?content|was this (?:page )?helpful\??|yes\s*no|previous|next|"
    r"report an issue|give feedback|share|print|back to top|last updated[^\n]*|\d+ min(?:ute)?s? read)\]?"
    r"(?:\([^)]*\))?\s*[›»→]?\s*)$", re.I)
EMPTY_LINK = re.compile(r"\[\s*\]\([^)]*\)")
# "## [Navigate to header: Install](https://...#install) Install" -> "## Install" (docs sites built with Mintlify)
HEADER_LINK = re.compile(r"\[(?:Navigate to header:|Link to heading|Direct link to)[^\]]*\]\([^)]*\)\s*", re.I)
COPY_BUTTON = re.compile(r"^\s*(?:copied\s*)?copy(?: prompt| to clipboard| code)?\s*$|^\s*copied\s*copy prompt\s*$", re.I)
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def clean_markdown(md: str) -> str:
    """Remove page furniture and images. Keep headings, text, links, and code blocks exactly."""
    out, in_code = [], False
    for line in (md or "").splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue
        line = IMAGE.sub("", EMPTY_LINK.sub("", HEADER_LINK.sub("", line))).rstrip()
        if NOISE.match(line) or COPY_BUTTON.match(line):
            continue
        out.append(line)
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def text_segments(text: str) -> list[dict]:
    """Untimed text: one segment per paragraph. Code blocks stay whole."""
    segs, buf, in_code = [], [], False
    for line in (text or "").splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            buf.append(line)
            continue
        if not line.strip() and not in_code:
            if buf:
                segs.append("\n".join(buf))
                buf = []
            continue
        buf.append(line)
    if buf:
        segs.append("\n".join(buf))
    return [{"start": 0.0, "end": 0.0, "text": s.strip()} for s in segs if s.strip()]


def drop_repeated_blocks(course: dict, share: float = 0.5, min_lessons: int = 4) -> None:
    """Remove page text that repeats in most lessons (help panels, menus, footers). Captions stay."""
    lectures = [l for ch in course["chapters"] for l in ch["lectures"]]
    if len(lectures) < min_lessons:
        return
    seen: dict = {}
    for l in lectures:
        for t in {s["text"] for s in l["segments"] if s["start"] == s["end"] and "```" not in s["text"]}:
            # page text, not captions; code blocks stay, even when many pages repeat them
            seen[t] = seen.get(t, 0) + 1
    common = {t for t, k in seen.items() if k >= max(3, share * len(lectures))}
    if not common:
        return
    for l in lectures:
        l["segments"] = [s for s in l["segments"] if s["start"] != s["end"] or s["text"] not in common]
        if not l["segments"]:
            l["caption_source"] = "none"


def words(text: str) -> int:
    return len((text or "").split())
