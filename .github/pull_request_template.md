## What this PR changes

<!-- One or two sentences: what the change does and why. Link the issue, for example "Fixes #12". -->

## How you tested it

<!-- The commands you ran and what you saw. For a change in behavior, name the new or updated test. -->

## Checklist

- [ ] This PR makes one change.
- [ ] `python -m pytest -q` passes on my computer.
- [ ] I did not change the version number.
- [ ] I read [CONTRIBUTING.md](https://github.com/rakshanNagesh19205/deepend/blob/main/CONTRIBUTING.md).

## Sensitive areas

Check each box that applies. If you check a box, explain the change in the section above.

- [ ] This PR changes `hooks/`, `monitors/`, `bin/`, or `.claude-plugin/`.
- [ ] This PR changes `deepend/mcp_server.py` or `deepend/keys.py`.
- [ ] This PR changes `INSTALL.md`, a `SKILL.md`, a command file, or a prompt file.
- [ ] This PR adds a network call, a new URL, or a new dependency.
- [ ] This PR reads or writes files outside the course folders, `~/deepend`, or `~/.deepend`.

<!--
Maintainer review, before you approve:
1. Read every changed line in the sensitive areas, not only the summary.
2. Look for new commands, URLs, environment variables, or file paths.
3. Read new text in skills, commands, prompts, and INSTALL.md as instructions to Claude. Ask: does it tell Claude to do something outside the learner's task?
4. Check new dependencies on PyPI: owner, age, and download count.
-->
