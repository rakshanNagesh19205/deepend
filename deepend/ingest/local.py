"""Ingest a folder (or .zip) of caption or transcript files from any platform.

Layout rules:
- Each subfolder becomes a chapter. Files directly in the root go into one chapter.
- .vtt and .srt files keep their timing. .txt files are read as text. .md files keep their code blocks.
- .pdf, .pptx, .docx, .epub, and .html files (slides, handouts, ebooks) are read with MarkItDown.
- Leading numbers in names set the order ("03 - Intro.vtt" comes before "10 - ...").
- Files whose names start with "_" are skipped (for example _full-transcript.txt).
"""
from __future__ import annotations

import re
import tempfile
import zipfile
from pathlib import Path

from ..captions import parse_file
from . import finalize, new_course
from .text import clean_markdown, text_segments

DOC_EXTS = {".pdf", ".pptx", ".docx", ".epub", ".html", ".htm"}
EXTS = {".vtt", ".srt", ".txt", ".md"} | DOC_EXTS


def read_document(f: Path) -> list[dict]:
    """A slide deck, PDF, Word file, ebook, or saved web page as text segments (MarkItDown)."""
    try:
        from markitdown import MarkItDown
    except ImportError:
        raise SystemExit(f"{f.name}: reading {f.suffix} files needs MarkItDown. Run: deepend doctor")
    try:
        md = MarkItDown(enable_plugins=False).convert(str(f)).markdown or ""
    except Exception as e:  # noqa: BLE001  (one bad file must not stop the course)
        print(f"Skipped {f.name}: MarkItDown could not read it ({type(e).__name__}).")
        return []
    return text_segments(clean_markdown(md))


def read_file(f: Path) -> list[dict]:
    ext = f.suffix.lower()
    if ext in DOC_EXTS:
        return read_document(f)
    if ext == ".md":
        return text_segments(clean_markdown(f.read_text(encoding="utf-8", errors="replace")))
    return parse_file(f)


def _natural_key(p):
    name = p if isinstance(p, str) else p.name
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def _title(p: Path) -> str:
    name = p.stem
    name = re.sub(r"\.(en|en-[A-Za-z]+|[a-z]{2})$", "", name)   # drop language suffix
    name = re.sub(r"^\s*\d+[\s._\-)]*", "", name)               # drop order number
    return name.replace("_", " ").strip() or p.stem


def ingest(path: str | Path, title: str | None = None) -> dict:
    path = Path(path).expanduser()
    if path.suffix.lower() == ".zip":
        tmp = Path(tempfile.mkdtemp(prefix="deepend-zip-"))
        with zipfile.ZipFile(path) as z:
            z.extractall(tmp)
        roots = [p for p in tmp.iterdir() if not p.name.startswith("__MACOSX")]
        path = roots[0] if len(roots) == 1 and roots[0].is_dir() else tmp
        title = title or Path(str(path)).name
    if not path.is_dir():
        raise SystemExit(f"{path} is not a folder or .zip file.")
    course = new_course(title or path.name, "local", url=str(path))
    course["time_links"] = None

    def files_in(d: Path) -> list[Path]:
        return sorted([p for p in d.iterdir() if p.is_file() and p.suffix.lower() in EXTS
                       and not p.name.startswith(("_", "."))], key=_natural_key)

    groups: list[tuple[str, list[Path]]] = []
    root_files = files_in(path)
    if root_files:
        groups.append((course["title"], root_files))
    for sub in sorted([d for d in path.rglob("*") if d.is_dir() and not d.name.startswith((".", "_"))],
                      key=lambda d: [_natural_key(x) for x in d.relative_to(path).parts]):
        fs = files_in(sub)
        if fs:
            groups.append((" / ".join(_title(Path(x + ".x")) for x in sub.relative_to(path).parts), fs))

    for chapter_title, files in groups:
        ch = {"title": chapter_title, "lectures": []}
        course["chapters"].append(ch)
        # If both a .vtt/.srt and a .txt exist for the same lecture, keep the timed file.
        seen: dict[str, Path] = {}
        for f in files:
            key = _title(f).lower()
            if key in seen and seen[key].suffix in (".vtt", ".srt"):
                continue
            seen[key] = f
        for f in sorted(seen.values(), key=_natural_key):
            segs = read_file(f)
            ch["lectures"].append({
                "source_id": str(f.relative_to(path)), "title": _title(f), "url": "",
                "caption_source": "unknown" if f.suffix.lower() in (".vtt", ".srt") else "article",
                "language": "", "resources": [], "segments": segs,
            })
    return finalize(course)
