# deepend user test

Synthetic learners use the real deepend plugin. A judge scores each session against 12 criteria. Use it before and after a change to see if learning got easier.

It uses [LangWatch Scenario](https://github.com/langwatch/scenario) to run the conversation. All three roles (tutor, learner, judge) are `claude -p` calls with your own Claude login. Nothing goes to LangWatch: the harness removes `LANGWATCH_API_KEY`.

## Run it

1. Install the harness once (about 3 minutes). The first line uses the Python of your deepend plugin, which is 3.10 or later:
   ```bash
   cd <the deepend plugin folder>
   ~/.deepend/runtime/venv/bin/python -m venv ~/.deepend-usertest/venv
   ~/.deepend-usertest/venv/bin/pip install -q -e ".[usertest]"
   DEEPEND_STATE=~/.deepend-usertest bash bin/deepend status
   ```
   The last line sets up the Python runtime that the tested plugin uses, so the first test call does not wait for it.
2. Check that the plugin loads (one small call, about 1 minute):
   ```bash
   ~/.deepend-usertest/venv/bin/python -m usertest.run --probe --course ai-prompting-for-everyone
   ```
   The probe tries 3 isolation settings, from strict to none, and saves the first one where deepend loads
   completely (commands, the tutor skill, and the MCP server). Later runs use the saved setting.
   - `strict`: none of your own plugins, hooks, MCP servers, or claude.ai connectors load.
   - `clean`: none of your own plugins, hooks, or claude.ai connectors load. Local MCP servers can load.
   - `none`: your whole Claude Code setup loads.
3. Run one learner:
   ```bash
   ~/.deepend-usertest/venv/bin/python -m usertest.run --course ai-prompting-for-everyone --persona maya
   ```
4. Run everything with one command: the probe (when no setting is saved), all 5 learners 2 times each (3 at a time), and the report.
   It runs in the background, keeps the Mac awake, and shows a notification when it is done:
   ```bash
   bash usertest/suite.sh ai-prompting-for-everyone
   ```
   Follow it with `tail -f ~/.deepend-usertest/suite.log`. You can close the Terminal window.
5. Open `~/.deepend-usertest/runs/latest/report.md`. It compares the pass rate of each check with the run before it. Each tutor call is saved in `calls/` in the run folder, so a call that hangs still shows its last steps.

## What it tests

| Learner | Who | Journey |
|---|---|---|
| maya | office manager, beginner, avoids code | first session |
| sam | senior developer, impatient, types "skip" | first session |
| lena | student with ADHD, drifts, 20-minute sessions | two days (tests the resume) |
| arjun | English is his second language | first session |
| pat | retired teacher, skeptical, asks "why?" | first session |

`python -m usertest.run --list` shows the personas and journeys. The criteria are in `rubric.py`.

## Safety and cost

- The test copies the course into a sandbox and gives it a fresh learner. Your library (`~/deepend`) and your state (`~/.deepend`) do not change.
- The tutor loads the plugin from this repository with `--plugin-dir`, in the isolation setting that the probe saved. It can use only the deepend tools, file tools, and `ls`/`cat`. The learner and the judge run with `--safe-mode`.
- `--budget` (default: 4 US dollars for each learner and window, as `claude` reports it) stops a learner when it is reached. On a Pro or Max plan, the calls count toward your usage limit.
- Results go to `~/.deepend-usertest/runs/<time>/`. They hold course content, so they stay out of the repository.

## Test the harness without model calls

```bash
USERTEST_CLAUDE=usertest/fake_claude.py python -m usertest.run --course <folder> --persona maya,lena --turns 4
```

The deepend test suite does this in `test_usertest_runs_end_to_end_with_a_fake_claude`.
