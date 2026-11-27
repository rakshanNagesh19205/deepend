"""The prepare pipeline: digest (correct + extract) -> plan (projects) -> specs. Every step resumes."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import prompts
from .captions import fmt_ts, to_marked_text
from .llm import LLMError, StopRun, extract_json, extract_tag, make_backend
from .store import (course_dir, iter_lectures, load_config, read_json, write_json,
                    write_text)

_TERM_RE = re.compile(r"\b(?:[A-Za-z]*\d[A-Za-z\d]*|[A-Z][a-z]+[A-Z][A-Za-z]*|[A-Z]{2,}[a-z]*|[a-z]+[A-Z][A-Za-z]*)\b")


def say(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- glossary

def build_glossary(root: Path, slug: str, course: dict, repo: str | None = None) -> list[str]:
    texts = [course["title"]]
    for ch, lec in iter_lectures(course):
        texts += [ch["title"], lec["title"], *lec.get("resources", [])]
    terms: dict[str, None] = {}
    for t in texts:
        for m in _TERM_RE.findall(t or ""):
            if len(m) > 1:
                terms[m] = None
    user = course_dir(root, slug) / "glossary.txt"
    if user.exists():
        for line in user.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                terms[line.strip()] = None
    if repo:
        rp = Path(repo).expanduser()
        for p in list(rp.rglob("*"))[:5000]:
            if any(part.startswith(".") for part in p.parts):
                continue
            if p.is_file() and p.suffix in (".py", ".ipynb", ".js", ".ts", ".md", ".json", ".yaml", ".yml"):
                terms[p.stem] = None
                if p.suffix in (".py", ".md") and p.stat().st_size < 200_000:
                    src = p.read_text(encoding="utf-8", errors="ignore")
                    for m in re.findall(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", src, re.M):
                        terms[m.split(".")[0]] = None
                    for m in re.findall(r"^#+\s+(.+)$", src, re.M):
                        for t in _TERM_RE.findall(m):
                            terms[t] = None
    out = sorted(terms, key=str.lower)
    write_text(course_dir(root, slug) / "glossary.generated.txt", "\n".join(out) + "\n")
    return out[:400]


# ---------------------------------------------------------------- digest

def _chunks(segments: list[dict], max_words: int) -> list[list[dict]]:
    out, cur, n = [], [], 0
    for s in segments:
        w = len(s["text"].split())
        if cur and n + w > max_words:
            out.append(cur)
            cur, n = [], 0
        cur.append(s)
        n += w
    if cur:
        out.append(cur)
    return out


def _digest_one(backend, cfg, course, ch, lec, glossary, out_path: Path, force: bool) -> str:
    text_hash = hashlib.sha1(json.dumps(lec["segments"]).encode()).hexdigest()[:12]
    old = read_json(out_path)
    if old and old.get("hash") == text_hash and not force:
        return "cached"
    base = {"id": lec["id"], "title": lec["title"], "chapter": ch["title"], "hash": text_hash,
            "caption_source": lec.get("caption_source"), "url": lec.get("url", ""),
            "offset": lec.get("offset", 0.0), "duration": lec.get("duration", 0)}
    if not lec["segments"]:
        write_json(out_path, {**base, "corrected": "", "corrections": [], "summary": [], "concepts": [],
                              "builds": "", "artifacts": [], "visual_only": [], "empty": True})
        return "empty"
    parts = _chunks(lec["segments"], cfg["max_words_per_digest_call"])
    corrected, meta_all = [], {"corrections": [], "summary": [], "concepts": [], "builds": [],
                               "artifacts": [], "visual_only": []}
    for i, part in enumerate(parts, 1):
        prompt = prompts.DIGEST.format(
            course_title=course["title"], chapter_title=ch["title"], lecture_title=lec["title"],
            lecture_id=lec["id"], part=i, parts=len(parts), caption_source=lec.get("caption_source", "unknown"),
            glossary=", ".join(glossary) or "(none)", transcript=to_marked_text(part))
        raw = backend.complete(prompt, tier="fast")
        fixed = extract_tag(raw, "corrected")
        meta_raw = extract_tag(raw, "meta")
        if fixed is None or meta_raw is None:
            raise LLMError(f"{lec['id']}: model output missing <corrected> or <meta>")
        meta = extract_json(meta_raw)
        corrected.append(fixed)
        for k in ("corrections", "summary", "concepts", "artifacts", "visual_only"):
            meta_all[k] += meta.get(k) or []
        if meta.get("builds"):
            meta_all["builds"].append(meta["builds"])
    seen, concepts = set(), []
    for c in meta_all["concepts"]:
        name = (c.get("name") or "").strip().lower()
        if name and name not in seen:
            seen.add(name)
            concepts.append({**c, "name": name})
    write_json(out_path, {**base, "corrected": "\n".join(corrected), "corrections": meta_all["corrections"],
                          "summary": meta_all["summary"], "concepts": concepts,
                          "builds": " ".join(meta_all["builds"]), "artifacts": meta_all["artifacts"],
                          "visual_only": meta_all["visual_only"]})
    return "done"


def apply_patches(text: str, corrections: list[dict]) -> str:
    """Apply the model's fixes locally, so the model never has to repeat the transcript."""
    for c in corrections:
        orig, fixed = (c.get("original") or "").strip(), (c.get("fixed") or "").strip()
        if not orig or not fixed or orig == fixed or len(orig) < 5:
            continue
        if (c.get("confidence") or "").lower() == "low":
            continue  # keep the original; the fix stays in corrections.md for the learner to check
        text = re.sub(rf"(?<![\w-]){re.escape(orig)}(?![\w-])", fixed, text, flags=re.I)
    return text


def _base(ch, lec, text_hash):
    return {"id": lec["id"], "title": lec["title"], "chapter": ch["title"], "hash": text_hash,
            "caption_source": lec.get("caption_source"), "url": lec.get("url", ""),
            "offset": lec.get("offset", 0.0), "duration": lec.get("duration", 0)}


def _hash(lec) -> str:
    return hashlib.sha1(json.dumps(lec["segments"]).encode()).hexdigest()[:12]


def _finish_meta(meta: dict) -> dict:
    seen, concepts = set(), []
    for c in meta.get("concepts") or []:
        name = (c.get("name") or "").strip().lower()
        if name and name not in seen:
            seen.add(name)
            concepts.append({**c, "name": name})
    b = meta.get("builds") or ""
    return {"corrections": meta.get("corrections") or [], "summary": meta.get("summary") or [],
            "concepts": concepts, "builds": " ".join(b) if isinstance(b, list) else b,
            "artifacts": meta.get("artifacts") or [], "visual_only": meta.get("visual_only") or []}


def _digest_batch(backend, cfg, course, batch, glossary, out_dir: Path) -> int:
    """Patch mode: several lectures in one call; the model returns only fixes and metadata."""
    blocks = []
    for ch, lec in batch:
        blocks.append(f'<lecture id="{lec["id"]}" title="{lec["title"]}" chapter="{ch["title"]}" '
                      f'captions="{lec.get("caption_source", "unknown")}">\n{to_marked_text(lec["segments"])}\n</lecture>')
    raw = backend.complete(prompts.DIGEST_PATCH.format(course_title=course["title"],
                                                       glossary=", ".join(glossary) or "(none)",
                                                       lectures="\n\n".join(blocks)), tier="fast")
    found = {m.group(1): m.group(2) for m in re.finditer(r'<meta id="(L\d+)">\s*(.*?)\s*</meta>', raw, re.S)}
    done = 0
    for ch, lec in batch:
        if lec["id"] not in found:
            continue  # missing from the answer: it stays undone and runs again next time
        meta = _finish_meta(extract_json(found[lec["id"]]))
        text = apply_patches(to_marked_text(lec["segments"]), meta["corrections"])
        write_json(out_dir / f"{lec['id']}.json", {**_base(ch, lec, _hash(lec)), "corrected": text, **meta})
        done += 1
    if done < len(batch):
        raise LLMError(f"answer covered {done} of {len(batch)} lectures")
    return done


def _batches(jobs, per_call: int, max_words: int):
    batch, words = [], 0
    for ch, lec in jobs:
        w = sum(len(s["text"].split()) for s in lec["segments"])
        if batch and (len(batch) >= per_call or words + w > max_words):
            yield batch
            batch, words = [], 0
        batch.append((ch, lec))
        words += w
    if batch:
        yield batch


def run_config(root: Path, slug: str) -> dict:
    """Config for one run. max_calls_per_run = "auto" is sized from the chosen pace and current usage."""
    cfg = load_config(root)
    if cfg.get("max_calls_per_run") == "auto":
        from .usage import calls_for_run
        try:
            cfg["max_calls_per_run"] = calls_for_run(root, slug, cfg)
        except Exception:
            cfg["max_calls_per_run"] = 15
    return cfg


def digest(root: Path, slug: str, force: bool = False, repo: str | None = None, only: list[str] | None = None) -> dict:
    cfg = run_config(root, slug)
    backend = make_backend(cfg, root, "prepare")
    course = read_json(course_dir(root, slug) / "course.json")
    glossary = build_glossary(root, slug, course, repo)
    out_dir = course_dir(root, slug) / "lectures"
    counts = {"done": 0, "cached": 0, "empty": 0, "failed": 0}
    failures, stopped = [], ""
    jobs = []
    for ch, lec in iter_lectures(course):
        if only and lec["id"] not in only:
            continue
        old = read_json(out_dir / f"{lec['id']}.json")
        if old and old.get("hash") == _hash(lec) and not force:
            counts["cached"] += 1
            continue
        words = sum(len(x["text"].split()) for x in lec["segments"])
        if words < int(cfg.get("min_words", 60)):  # empty or tiny (intros, outros): no model call
            write_json(out_dir / f"{lec['id']}.json", {**_base(ch, lec, _hash(lec)),
                       "corrected": to_marked_text(lec["segments"]) if lec["segments"] else "",
                       "corrections": [], "summary": [lec["title"]] if lec["segments"] else [],
                       "concepts": [], "builds": "", "artifacts": [], "visual_only": [], "empty": not lec["segments"],
                       "tiny": bool(lec["segments"])})
            counts["empty"] += 1
            continue
        jobs.append((ch, lec))

    if cfg.get("digest_mode", "full") == "patch":
        units = list(_batches(jobs, int(cfg.get("lectures_per_call", 4)), int(cfg["max_words_per_digest_call"])))
        run = lambda b: _digest_batch(backend, cfg, course, b, glossary, out_dir)  # noqa: E731
    else:
        units = [[j] for j in jobs]
        run = lambda b: (_digest_one(backend, cfg, course, b[0][0], b[0][1], glossary,  # noqa: E731
                                     out_dir / f"{b[0][1]['id']}.json", True), 1)[1]
    from . import status
    total = counts["cached"] + counts["empty"] + len(jobs)
    status.update(root, "prepare", "reading lectures", total - len(jobs), total)
    pool = ThreadPoolExecutor(max_workers=max(1, int(cfg.get("concurrency", 2))))
    futs = {pool.submit(run, u): u for u in units}
    n = 0
    for fut in as_completed(futs):
        unit = futs[fut]
        try:
            counts["done"] += fut.result()
        except StopRun as e:
            stopped = stopped or str(e)
            pool.shutdown(wait=False, cancel_futures=True)
        except Exception as e:  # keep going; report at the end
            counts["failed"] += len(unit)
            failures.append(f"{unit[0][1]['id']}..{unit[-1][1]['id']}: {e}")
        n += 1
        say(f"  digest {n}/{len(units)}  {unit[0][1]['id']}{'..' + unit[-1][1]['id'] if len(unit) > 1 else ''}")
        status.update(root, "prepare", "reading lectures",
                      total - len(jobs) + counts["done"], total, f"{backend.calls} model calls")
    pool.shutdown(wait=True)
    left = sum(1 for _, lec in jobs if not (out_dir / f"{lec['id']}.json").exists()
               or (read_json(out_dir / f"{lec['id']}.json") or {}).get("hash") != _hash(lec))
    if failures:
        write_text(course_dir(root, slug) / "digest_failures.txt", "\n".join(failures) + "\n")
    return {**counts, "failures": failures, "stopped": stopped, "remaining": left, "calls": backend.calls}


def load_digests(root: Path, slug: str) -> dict[str, dict]:
    d = course_dir(root, slug) / "lectures"
    return {p.stem: read_json(p) for p in sorted(d.glob("L*.json"))} if d.exists() else {}


# ---------------------------------------------------------------- knowledge base

def known_concepts(root: Path) -> list[str]:
    out = []
    for p in sorted((root / "kb").glob("*.md")):
        if p.name.startswith("_"):
            continue
        head = p.read_text(encoding="utf-8")[:1500]
        if re.search(r"^status:\s*mastered\s*$", head, re.M):
            m = re.search(r"^concept:\s*(.+)$", head, re.M)
            out.append((m.group(1) if m else p.stem).strip().strip('"').lower())
    return out


# ---------------------------------------------------------------- learner context

def load_learner(root: Path) -> str:
    """Return the filled-in parts of learner.md, or "" if the learner has not filled it in."""
    p = root / "learner.md"
    if not p.exists():
        return ""
    text = re.sub(r"<!--.*?-->", "", p.read_text(encoding="utf-8"), flags=re.S)
    lines = []
    for line in text.splitlines():
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        if t.startswith("- ") and t.rstrip().endswith(":"):
            continue  # empty field such as "- Role:"
        lines.append(line)
    return "\n".join(lines).strip()


# ---------------------------------------------------------------- plan

TYPES = ("build", "analysis", "scenario", "capstone", "gap")


def _normalize_project(p: dict) -> dict:
    t = (p.get("type") or "build").lower()
    if t == "exercise":  # older plans: an exercise is an invented build
        t = "build"
        p.setdefault("origin", "invented")
    p["type"] = t if t in TYPES else "build"
    p["origin"] = p.get("origin") if p.get("origin") in ("course", "invented") else "course"
    p.setdefault("prereqs", [])
    p.setdefault("concepts", [])
    return p

def source_note(course: dict) -> str:
    """The "Source:" line of the plan prompts. Pages from free sites are reference text, not a teacher's order."""
    if course.get("source") != "pages":
        return course.get("source", "")
    names = [s["title"] for s in course.get("sources") or [] if s.get("lessons")]
    many = f"{len(names)} free sources ({', '.join(names[:5])})" if len(names) > 1 else "free public pages"
    return (f"{many}. These pages are reference text, not a recorded course, so their order is not a teaching "
            "order. Order the projects by what the learner builds, from the simplest to the hardest. One "
            "project can use lessons from more than one source. Prefer the teaching pages (tutorials, guides, "
            "concepts) over reference pages. Explain each new term in plain words the first time.")


def plan(root: Path, slug: str, force: bool = False) -> dict:
    path = course_dir(root, slug) / "projects.json"
    if path.exists() and not force:
        return read_json(path)
    missing = [lec["id"] for _, lec in iter_lectures(read_json(course_dir(root, slug) / "course.json"))
               if not (course_dir(root, slug) / "lectures" / f"{lec['id']}.json").exists()]
    if missing:
        raise StopRun(f"{len(missing)} lectures are not digested yet. Run prepare again to finish them first.")
    cfg = run_config(root, slug)
    backend = make_backend(cfg, root, "prepare")
    course = read_json(course_dir(root, slug) / "course.json")
    dg = load_digests(root, slug)
    lines = []
    for ch, lec in iter_lectures(course):
        d = dg.get(lec["id"], {})
        mins = round((lec.get("duration") or 0) / 60)
        concepts = ", ".join(c["name"] for c in d.get("concepts", [])[:8])
        builds = (d.get("builds") or "")[:200].replace("\n", " ")
        lines.append(f"- {lec['id']} [{ch['title'][:40]}] {lec['title']} ({mins}m) :: {builds or '-'} :: {concepts or '-'}")
    known = known_concepts(root)
    raw = backend.complete(prompts.PLAN.format(course_title=course["title"], source=source_note(course),
                                               learner=load_learner(root) or "(empty)",
                                               known=", ".join(known) or "(none yet)",
                                               outline="\n".join(lines)), tier="smart")
    data = extract_json(raw)
    projects = [_normalize_project(p) for p in (data.get("projects") or [])
                if (p.get("type") or "").lower() != "capstone"]
    all_ids = [lec["id"] for _, lec in iter_lectures(course)]
    used = {l for p in projects for l in p.get("lectures", [])}
    missing = [i for i in all_ids if i not in used]
    if missing and projects:  # never drop lectures: attach each to the project before it
        for lid in missing:
            idx = all_ids.index(lid)
            target = projects[-1]
            for p in projects:
                if p.get("lectures") and min(all_ids.index(x) for x in p["lectures"] if x in all_ids) <= idx:
                    target = p
            target.setdefault("lectures", []).append(lid)
    for p in projects:
        p["lectures"] = sorted({x for x in p.get("lectures", []) if x in all_ids}, key=all_ids.index)
    if projects:
        projects.append(_capstone(data.get("capstone") or {}, projects, dg))
    data = {"projects": projects, "skipped_known": data.get("skipped_known") or [],
            "known_at_plan_time": known, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    write_json(path, data)
    return data


def _capstone(cap: dict, projects: list[dict], dg: dict) -> dict:
    """The final invented project. Built from the model's capstone, or a default if it gave none."""
    if not cap.get("concepts"):
        from collections import Counter
        counts = Counter(c["name"] for d in dg.values() for c in d.get("concepts", []))
        cap["concepts"] = [name for name, _ in counts.most_common(8)]
    ctype = (cap.get("type") or "build").lower()
    return {"id": "cap", "title": cap.get("title") or "Capstone: put it all together",
            "origin": "invented", "type": "capstone",
            "capstone_kind": ctype if ctype in ("build", "analysis", "scenario") else "build",
            "lectures": [], "goal": cap.get("goal") or "One larger task that uses most course concepts together.",
            "concepts": cap["concepts"], "prereqs": [p["id"] for p in projects],
            "estimate_minutes": int(cap.get("estimate_minutes") or 180)}


# ---------------------------------------------------------------- specs

def time_link(course: dict, lec: dict, seconds: float) -> str:
    url = lec.get("url") or ""
    if not url:
        return ""
    t = int((lec.get("offset") or 0) + (seconds or 0))
    if course.get("time_links") == "youtube":
        return f"{url}{'&' if '?' in url else '?'}t={t}s"
    if course.get("time_links") == "udemy":
        return f"{url}?start={t}"
    return url


def write_project_files(root: Path, slug: str, project: dict, raw: str) -> None:
    pdir = course_dir(root, slug) / "projects" / project["id"]
    spec = extract_tag(raw, "spec")
    if not spec:
        raise LLMError(f"{project['id']}: model output has no <spec> block")
    write_text(pdir / "spec.md", spec + "\n")
    write_text(pdir / "read.md", (extract_tag(raw, "reading") or "") + "\n")
    write_text(pdir / ".solution.md", (extract_tag(raw, "solution") or "") + "\n")
    checks_raw = extract_tag(raw, "checks")
    write_json(pdir / "checks.json", extract_json(checks_raw) if checks_raw else [])


def specs(root: Path, slug: str, force: bool = False, only: list[str] | None = None) -> dict:
    cfg = run_config(root, slug) if not only else load_config(root)
    if only and cfg.get("max_calls_per_run") == "auto":
        cfg["max_calls_per_run"] = len(only)
    backend = make_backend(cfg, root, "spec" if only else "prepare")
    course = read_json(course_dir(root, slug) / "course.json")
    lec_by_id = {lec["id"]: (ch, lec) for ch, lec in iter_lectures(course)}
    dg = load_digests(root, slug)
    plan_data = read_json(course_dir(root, slug) / "projects.json")
    style = (root / "style.md").read_text(encoding="utf-8") if (root / "style.md").exists() else "Plain, short sentences."
    glossary = (course_dir(root, slug) / "glossary.generated.txt")
    glossary = glossary.read_text(encoding="utf-8").replace("\n", ", ")[:6000] if glossary.exists() else ""
    titles = {p["id"]: p["title"] for p in plan_data["projects"]}
    learner = load_learner(root) or "(empty)"
    counts = {"done": 0, "cached": 0, "failed": 0}
    failures = []

    def build(p):
        pdir = course_dir(root, slug) / "projects" / p["id"]
        if (pdir / "spec.md").exists() and not force:
            return "cached"
        blocks, words = [], 0
        if p.get("type") == "capstone":  # no own lectures: give the whole course outline
            for ch, lec in iter_lectures(course):
                d = dg.get(lec["id"]) or {}
                if d.get("summary"):
                    blocks.append(f"- {lec['id']} {lec['title']} ({time_link(course, lec, 0) or 'no link'}): "
                                  + "; ".join(d["summary"][:4]))
        for lid in p["lectures"]:
            ch, lec = lec_by_id[lid]
            d = dg.get(lid) or {}
            body = d.get("corrected") or ""
            w = len(body.split())
            if words + w > cfg["max_words_per_spec_call"]:
                body = "SUMMARY ONLY (transcript too long):\n- " + "\n- ".join(d.get("summary", []))
            words += len(body.split())
            vis = "; ".join(f"{v.get('at')}: {v.get('why')}" for v in d.get("visual_only", []))
            blocks.append(f"### {lid} — {lec['title']}\nLink: {time_link(course, lec, 0) or '(none)'}\n"
                          f"Visual-only moments: {vis or 'none'}\n\n{body}\n")
        ptype = p.get("type", "build")
        rules = prompts.TYPE_RULES.get(ptype, prompts.TYPE_RULES["build"])
        if ptype == "capstone":
            rules += "\n\nResult kind: " + prompts.TYPE_RULES.get(p.get("capstone_kind", "build"), "")
        prompt = prompts.SPEC.format(
            course_title=course["title"], project_id=p["id"], project_title=p["title"],
            project_goal=p.get("goal", ""), project_type=ptype, project_origin=p.get("origin", "course"),
            learner=learner, type_rules=rules, concepts=", ".join(p.get("concepts", [])),
            prereqs=", ".join(f"{x} {titles.get(x, '')}" for x in p.get("prereqs", [])) or "none",
            style=style, lectures="\n".join(blocks), glossary=glossary)
        write_project_files(root, slug, p, backend.complete(prompt, tier="smart", max_tokens=24000))
        return "done"

    todo = [p for p in plan_data["projects"] if not only or p["id"] in only]
    with ThreadPoolExecutor(max_workers=max(1, min(3, int(cfg.get("concurrency", 2))))) as pool:
        futs = {pool.submit(build, p): p for p in todo}
        stopped = ""
        from . import status
        status.update(root, "spec" if only else "prepare", "writing project specs", 0, len(todo))
        for n, fut in enumerate(as_completed(futs), 1):
            p = futs[fut]
            try:
                counts[fut.result()] += 1
            except StopRun as e:
                stopped = stopped or str(e)
                pool.shutdown(wait=False, cancel_futures=True)
            except Exception as e:
                counts["failed"] += 1
                failures.append(f"{p['id']} {p['title']}: {e}")
            say(f"  spec {n}/{len(todo)}  {p['id']} {p['title'][:60]}")
            status.update(root, "spec" if only else "prepare", "writing project specs", n, len(todo))
    return {**counts, "failures": failures, "stopped": stopped}


# ---------------------------------------------------------------- report

def corrections_report(root: Path, slug: str) -> str:
    dg = load_digests(root, slug)
    rows = ["| Lecture | At | Original | Fixed | Confidence |", "|---|---|---|---|---|"]
    for lid, d in dg.items():
        for c in d.get("corrections", []):
            rows.append(f"| {lid} | {c.get('at','')} | {c.get('original','')} | {c.get('fixed','')} | {c.get('confidence','')} |")
    text = "# Transcript corrections\n\nCheck the low-confidence rows against the video if a chapter does not make sense.\n\n" + "\n".join(rows) + "\n"
    write_text(course_dir(root, slug) / "corrections.md", text)
    return text


def fmt(seconds) -> str:
    return fmt_ts(seconds)
