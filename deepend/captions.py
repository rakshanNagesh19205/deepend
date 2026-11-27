"""Parse caption files (WebVTT, SRT, plain text) into clean, timed segments.

Handles the "rolling" captions that YouTube auto-captions produce, where each
cue repeats the previous line before adding a new one.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

_TS = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
_CUE_RE = re.compile(rf"{_TS}\s*-->\s*{_TS}")
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _secs(h, m, s, ms) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def _clean(line: str) -> str:
    line = _TAG_RE.sub("", line)
    line = html.unescape(line)
    line = line.replace("​", "")
    return _WS_RE.sub(" ", line).strip()


def parse_timed(text: str) -> list[dict]:
    """Parse VTT or SRT text. Returns [{start, end, text}] with duplicates removed."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", text)
    segments: list[dict] = []
    last_line = ""
    for block in blocks:
        lines = [l for l in block.split("\n") if l.strip()]
        idx = next((i for i, l in enumerate(lines) if _CUE_RE.search(l)), None)
        if idx is None:
            continue
        m = _CUE_RE.search(lines[idx])
        start = _secs(*m.groups()[0:4])
        end = _secs(*m.groups()[4:8])
        new_lines = []
        for raw in lines[idx + 1:]:
            line = _clean(raw)
            if not line or line == last_line:
                continue
            new_lines.append(line)
            last_line = line
        if not new_lines:
            continue
        seg_text = " ".join(new_lines)
        if segments and segments[-1]["text"] == seg_text:
            segments[-1]["end"] = end
            continue
        segments.append({"start": round(start, 2), "end": round(end, 2), "text": seg_text})
    return segments


def parse_plain(text: str) -> list[dict]:
    """Plain transcript with no timing. Optional [mm:ss] or mm:ss line prefixes are used."""
    segments = []
    ts_re = re.compile(r"^\[?(?:(\d+):)?(\d{1,2}):(\d{2})\]?\s*(.*)$")
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = ts_re.match(line)
        if m:
            start = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            body = m.group(4).strip()
            if body:
                segments.append({"start": float(start), "end": float(start), "text": body})
        else:
            start = segments[-1]["start"] if segments else 0.0
            segments.append({"start": start, "end": start, "text": _clean(line)})
    return segments


def parse_file(path: Path) -> list[dict]:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return parse_any(text)


def parse_any(text: str) -> list[dict]:
    if "-->" in text:
        return parse_timed(text)
    return parse_plain(text)


def fmt_ts(seconds: float) -> str:
    seconds = int(seconds or 0)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def to_marked_text(segments: list[dict], every: float = 30.0) -> str:
    """Join segments into prose with a [mm:ss] marker about every `every` seconds."""
    out: list[str] = []
    next_mark = -1.0
    for seg in segments:
        if seg["start"] >= next_mark:
            out.append(f"\n[{fmt_ts(seg['start'])}] ")
            next_mark = seg["start"] + every
        out.append(seg["text"] + " ")
    return "".join(out).strip()
