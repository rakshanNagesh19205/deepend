"""Check the plugin files that Claude Code reads.

A broken file here stops the plugin from loading for every user, so CI runs
this script on every pull request. It uses only the Python standard library.

Run it from the repository root:  python .github/scripts/validate_plugin.py
"""
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
errors: list[str] = []


def fail(path: Path, message: str) -> None:
    errors.append(f"{path.relative_to(ROOT)}: {message}")


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(path, f"not valid JSON ({exc})")
        return None


# 1. Every JSON file that Claude Code reads must parse.
json_files = [
    *sorted((ROOT / ".claude-plugin").glob("*.json")),
    *sorted((ROOT / "hooks").glob("*.json")),
    *sorted((ROOT / "monitors").glob("*.json")),
    *sorted((ROOT / "deepend" / "template").rglob("*.json")),
]
data = {path: load_json(path) for path in json_files}

# 2. plugin.json needs a name and a version, and the version must match pyproject.toml.
plugin_path = ROOT / ".claude-plugin" / "plugin.json"
plugin = data.get(plugin_path)
if plugin is None and plugin_path not in data:
    fail(plugin_path, "file is missing")
elif isinstance(plugin, dict):
    for key in ("name", "version", "description"):
        if not plugin.get(key):
            fail(plugin_path, f'"{key}" is missing or empty')
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    py_version = pyproject.get("project", {}).get("version")
    if plugin.get("version") and py_version and plugin["version"] != py_version:
        fail(plugin_path, f'version {plugin["version"]} does not match pyproject.toml version {py_version}')

# 3. Each plugin in marketplace.json needs a name and a source folder that exists.
market_path = ROOT / ".claude-plugin" / "marketplace.json"
market = data.get(market_path)
if isinstance(market, dict):
    plugins = market.get("plugins")
    if not plugins:
        fail(market_path, '"plugins" is missing or empty')
    for i, entry in enumerate(plugins or []):
        if not entry.get("name"):
            fail(market_path, f'plugins[{i}] has no "name"')
        source = entry.get("source")
        if isinstance(source, str) and not (ROOT / source).exists():
            fail(market_path, f'plugins[{i}] source "{source}" does not exist')

# 4. Every ${CLAUDE_PLUGIN_ROOT}/<path> in a plugin file must point to a file that exists.
for path, content in data.items():
    if content is None:
        continue
    for ref in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", json.dumps(content)):
        if not (ROOT / ref).exists():
            fail(path, f'"${{CLAUDE_PLUGIN_ROOT}}/{ref}" points to a file that does not exist')

# 5. Every SKILL.md needs frontmatter with a name and a description.
skills = sorted(p for p in ROOT.rglob("SKILL.md") if ".git" not in p.parts)
for path in skills:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        fail(path, "no frontmatter (the file must start with --- and a closing ---)")
        continue
    fields = dict(
        line.split(":", 1) for line in match.group(1).splitlines() if ":" in line and not line.startswith(" ")
    )
    fields = {k.strip(): v.strip() for k, v in fields.items()}
    name = fields.get("name", "")
    if not name:
        fail(path, 'frontmatter has no "name"')
    elif name != path.parent.name:
        fail(path, f'frontmatter name "{name}" does not match the folder name "{path.parent.name}"')
    elif not re.fullmatch(r"[a-z0-9-]{1,64}", name):
        fail(path, f'name "{name}" must use only lowercase letters, numbers, and hyphens (64 characters at most)')
    description = fields.get("description", "")
    if not description:
        fail(path, 'frontmatter has no "description"')
    elif len(description) > 1024:
        fail(path, f"description is {len(description)} characters; the limit is 1024")

if errors:
    print(f"Plugin check failed with {len(errors)} problem(s):")
    for error in errors:
        print(f"  - {error}")
    sys.exit(1)

print(f"Plugin check passed: {len(json_files)} JSON files, {len(skills)} skill(s).")
