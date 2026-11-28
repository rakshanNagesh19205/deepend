"""deepend: learn anything new by building, from free resources or your own files, with a tutor agent."""


def _version() -> str:
    """The version in pyproject.toml (one place to change it); the installed package metadata as a fallback."""
    import re
    from pathlib import Path
    p = Path(__file__).resolve().parent.parent / "pyproject.toml"
    try:
        m = re.search(r'^version = "([^"]+)"', p.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1)
    except OSError:
        pass
    try:
        from importlib.metadata import version
        return version("deepend")
    except Exception:  # noqa: BLE001
        return "unknown"


__version__ = _version()
