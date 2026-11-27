"""Keys for optional free services (for now only Firecrawl), kept on this computer only.

The file is ~/.deepend/keys.json with mode 600. An environment variable wins over the file. deepend never
prints a key, never writes it into a course folder, and never sends it anywhere but to its own service.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .store import state_dir

ENV = {"firecrawl": "FIRECRAWL_API_KEY"}


def path() -> Path:
    return state_dir() / "keys.json"


def _read() -> dict:
    try:
        return json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(name: str) -> str:
    return (os.environ.get(ENV.get(name, "")) or _read().get(name) or "").strip()


def source(name: str) -> str:
    """Where the key comes from: "env", "file", or "" (no key). For doctor; never the key itself."""
    if os.environ.get(ENV.get(name, "")):
        return "env"
    return "file" if _read().get(name) else ""


def _write(data: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.chmod(p, 0o600)


def put(name: str, value: str) -> None:
    data = _read()
    data[name] = value.strip()
    _write(data)


def remove(name: str) -> bool:
    data = _read()
    if name not in data:
        return False
    del data[name]
    _write(data)
    return True


def looks_valid(name: str, value: str) -> bool:
    value = value.strip()
    if name == "firecrawl":
        return value.startswith("fc-") and len(value) >= 20 and " " not in value
    return bool(value)
