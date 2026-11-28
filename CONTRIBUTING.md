# Contributing to deepend

Thank you for your help. Read this page before you open a pull request (PR). It saves time for you and for the maintainer.

For a security problem, do not open an issue or a PR. Follow [SECURITY.md](SECURITY.md).

## Before you start

- **Small fix** (a typo, a clear bug with a test): open a PR.
- **Larger change** (a new feature, a new command, a change of behavior): open an issue first. Wait for a reply before you write the code.
- **Change to a sensitive file:** open an issue first. These files run code or give instructions on the learner's computer:
  - `hooks/`, `monitors/`, `bin/`, `.claude-plugin/`
  - `deepend/mcp_server.py`, `deepend/keys.py`
  - `INSTALL.md`, any `SKILL.md`, the command files, and the prompt files

## Set up

1. Fork the repository, and clone your fork.
2. Make a Python environment (Python 3.10 or later):
   ```
   python -m venv .venv
   source .venv/bin/activate
   ```
3. Install deepend with the test tools:
   ```
   pip install -e ".[dev,usertest]"
   ```
4. Run the tests:
   ```
   python -m pytest -q
   ```
5. Run the plugin check (Python 3.11 or later):
   ```
   python .github/scripts/validate_plugin.py
   ```

The tests never use the network and never touch your real `~/.deepend` folder.

## Rules for a pull request

1. Make one change in each PR.
2. Add or update a test for each change in behavior.
3. Make sure the tests and the plugin check pass. CI runs both on every PR, and a PR cannot merge until they pass.
4. Do not change the version number in `pyproject.toml` or `.claude-plugin/plugin.json`. The maintainer changes it at release.
5. Explain in the PR description what the change does and why.

Every PR needs the maintainer's approval before it can merge. If this is your first PR, the maintainer must also approve before the CI workflows run.

## What the maintainer does not accept

- New network calls, analytics, or telemetry without an issue first.
- Code that reads or changes files outside the course folders, `~/deepend`, or `~/.deepend`.
- New dependencies without an issue first.
- Features that need a paid service. deepend uses free tools only.
- Text in a skill, a command, or a prompt that tells Claude to do something outside the learner's task.

## Writing style

deepend's docs, prompts, and tutor messages use short, plain sentences. Use one idea in each sentence and common words. Explain each new term the first time you use it.

## License

By contributing, you agree that your contribution is under the [MIT License](LICENSE).
