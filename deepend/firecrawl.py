"""Firecrawl, called from deepend's own code: zero Claude tokens, and nothing to set up.

- No key: the free keyless service (rate limited, about 1,000 credits each month for each network).
- FIRECRAWL_API_KEY or `deepend key firecrawl`: a free account, with its own limit.
- FIRECRAWL_API_URL: your own Firecrawl server (self-hosted), with no credit limit.

Costs on the cloud service: 1 credit for each page, 2 credits for each 10 search results.
When Firecrawl stops (credits, rate limit, service down), the caller switches to the backup reader.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from . import keys

CLOUD = "https://api.firecrawl.dev"


class PageFailed(Exception):
    """Firecrawl could not read this one page. The next page can still work."""


class Stop(Exception):
    """Firecrawl cannot be used for the rest of this run. `reason`: credits, rate, key, or down."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


def _post(url: str, body: dict, headers: dict, timeout: float = 90) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode("utf-8", "replace") or "{}")
        except ValueError:
            data = {}
        return e.code, data
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, {"error": str(e)}


class Client:
    def __init__(self, post=None, key: str | None = None, base: str | None = None):
        self.base = (base or os.environ.get("FIRECRAWL_API_URL") or CLOUD).rstrip("/")
        self.key = keys.get("firecrawl") if key is None else key
        self.post = post or _post
        self.credits = 0          # what this run used on the cloud service (estimate from the published costs)
        self.stopped: str = ""    # the Stop reason, once Firecrawl is off for this run
        self.fails = 0            # failures in a row: 2 in a row switch Firecrawl off for this run

    @property
    def mode(self) -> str:
        if self.base != CLOUD:
            return "self-hosted"
        return "free account" if self.key else "free service, no key"

    def _call(self, path: str, body: dict) -> dict:
        if self.stopped:
            raise Stop(self.stopped)
        headers = {"Content-Type": "application/json", "User-Agent": "deepend"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        status, data = self.post(self.base + path, body, headers)
        detail = str(data.get("error") or data.get("message") or "")[:200]
        reason = {402: "credits", 429: "rate", 401: "key", 403: "key"}.get(status)
        if reason:
            self.stopped = reason
            raise Stop(reason, detail)
        if status == 0 or status >= 500 or status == 408:
            self.fails += 1
            if self.fails >= 2:
                self.stopped = "down"
                raise Stop("down", detail)
            raise PageFailed(detail)
        self.fails = 0
        return data

    def scrape(self, url: str) -> dict | None:
        """One page as Markdown, with its title and links. None if Firecrawl could not read this page."""
        try:
            data = self._call("/v2/scrape", {"url": url, "formats": ["markdown", "links"],
                                             "onlyMainContent": True, "timeout": 60000})
        except PageFailed:
            return None
        self.credits += 1
        d = data.get("data") or {}
        if not data.get("success", bool(d)) or not d.get("markdown"):
            return None
        meta = d.get("metadata") or {}
        status = int(meta.get("statusCode") or 200)
        if status >= 400:
            return None
        return {"url": meta.get("sourceURL") or meta.get("url") or url, "title": meta.get("title") or "",
                "markdown": d.get("markdown") or "", "links": [l for l in d.get("links") or [] if isinstance(l, str)],
                "reader": "firecrawl"}

    def search(self, query: str, limit: int = 10) -> list[dict]:
        try:
            data = self._call("/v2/search", {"query": query, "limit": limit})
        except PageFailed:
            data = self._call("/v2/search", {"query": query, "limit": limit})     # one more try
        d = data.get("data")
        rows = d.get("web") if isinstance(d, dict) else d
        rows = [r for r in rows or [] if isinstance(r, dict) and r.get("url")]
        self.credits += 2 * max(1, -(-len(rows) // 10))
        return [{"url": r["url"], "title": r.get("title") or "", "description": r.get("description") or ""}
                for r in rows]
