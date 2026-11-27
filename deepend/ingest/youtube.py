"""Ingest a YouTube video or playlist with yt-dlp (captions only, no video download).

Run this on your own computer. yt-dlp must be installed: pip install yt-dlp
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..captions import parse_file
from . import finalize, new_course


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def _pick_sub(files: list[Path], info: dict, lang: str) -> tuple[Path | None, str]:
    manual = set((info.get("subtitles") or {}).keys())
    def lang_of(p: Path) -> str:
        parts = p.name.split(".")
        return parts[-2] if len(parts) >= 3 else ""
    cands = []
    for p in files:
        code = lang_of(p)
        if not (code == lang or code.startswith(lang + "-") or code.startswith(lang + "_")):
            continue
        is_manual = code in manual
        # Prefer: manual, exact code, not "-orig" variants, vtt over srt.
        score = (0 if is_manual else 1, 0 if code == lang else 1,
                 1 if code.endswith("orig") else 0, 0 if p.suffix == ".vtt" else 1)
        cands.append((score, p, "manual" if is_manual else "auto"))
    if not cands:
        return None, "none"
    cands.sort(key=lambda c: c[0])
    return cands[0][1], cands[0][2]


def _slice(segments: list[dict], start: float, end: float) -> list[dict]:
    return [s for s in segments if start <= s["start"] < end]


def ingest(url: str, lang: str = "en", split_chapters: str = "auto",
           title: str | None = None, ytdlp: str = "yt-dlp", keep_dir: str | None = None) -> dict:
    exe = shutil.which(ytdlp)
    if not exe:
        raise SystemExit("yt-dlp is not installed. Run: pip install -U yt-dlp")
    work = Path(keep_dir) if keep_dir else Path(tempfile.mkdtemp(prefix="deepend-yt-"))
    work.mkdir(parents=True, exist_ok=True)

    meta = _run([exe, "-J", "--flat-playlist", url])
    if meta.returncode != 0:
        raise SystemExit(f"yt-dlp could not read {url}:\n{meta.stderr[-2000:]}")
    top = json.loads(meta.stdout)
    is_playlist = top.get("_type") == "playlist"

    cmd = [exe, "--skip-download", "--write-subs", "--write-auto-subs",
           "--sub-langs", f"{lang},{lang}-*,{lang}.*", "--sub-format", "vtt/srt/best",
           "--write-info-json", "--ignore-errors", "--no-overwrites",
           "--sleep-requests", "1",
           "-o", "%(playlist_index|0)04d__%(id)s.%(ext)s", "-P", str(work), url]
    res = _run(cmd)
    infos = sorted(work.glob("*.info.json"))   # playlist order comes from the 0001__ prefix
    if not infos:
        raise SystemExit(f"yt-dlp returned no videos.\n{res.stderr[-2000:]}")

    course = new_course(title or top.get("title") or "YouTube course", "youtube",
                        url=top.get("webpage_url") or url, source_id=top.get("id", ""))
    course["time_links"] = "youtube"
    chapter = {"title": top.get("title") or "Videos", "lectures": []}
    course["chapters"].append(chapter)

    for info_path in infos:
        info = json.loads(info_path.read_text(encoding="utf-8"))
        if info.get("_type") == "playlist":
            continue
        stem = info_path.name[: -len(".info.json")]
        subs = [p for p in work.glob(stem + ".*") if p.suffix in (".vtt", ".srt")]
        sub, source = _pick_sub(subs, info, lang)
        segments = parse_file(sub) if sub else []
        vurl = info.get("webpage_url") or f"https://www.youtube.com/watch?v={info.get('id')}"
        chapters = info.get("chapters") or []
        split = (split_chapters == "yes") or (split_chapters == "auto" and not is_playlist and len(chapters) >= 3)
        if split and chapters:
            if not is_playlist:
                course["chapters"] = []
            ch = {"title": info.get("title", "Video"), "lectures": []}
            course["chapters"].append(ch)
            for c in chapters:
                ch["lectures"].append({
                    "source_id": f"{info.get('id')}@{int(c.get('start_time', 0))}",
                    "title": c.get("title") or "Part",
                    "url": vurl, "offset": float(c.get("start_time") or 0),
                    "duration": float((c.get("end_time") or 0) - (c.get("start_time") or 0)),
                    "caption_source": source, "language": lang, "resources": [],
                    "segments": _slice(segments, c.get("start_time", 0), c.get("end_time", 1e12)),
                })
        else:
            chapter["lectures"].append({
                "source_id": info.get("id", ""), "title": info.get("title", "Video"),
                "url": vurl, "offset": 0.0, "duration": float(info.get("duration") or 0),
                "caption_source": source, "language": lang, "resources": [],
                "description": (info.get("description") or "")[:2000],
                "segments": segments,
            })
    course["chapters"] = [c for c in course["chapters"] if c["lectures"]]
    if not keep_dir:
        shutil.rmtree(work, ignore_errors=True)
    return finalize(course)
