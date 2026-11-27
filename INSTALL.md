# Install deepend (instructions for Claude Code)

You are Claude Code. The user asked you to install deepend. Follow these steps in order. When you finish, deepend is a Claude Code plugin: the `/deepend:` commands work in every folder, and the user picks one folder for their courses.

## Rules for this install

1. Before each step, say in one line what it does. After each step, say in one line what now works.
2. Show each command before you run it.
3. Ask before you install a program or change a file outside these folders: the Claude Code plugin folders and `~/.deepend`.
4. If a step fails, show the cause and the fix in 2 lines. Try the fix one time. If it fails again, stop and tell the user.
5. Every step is safe to run again. If something is already done, say so and go to the next step.
6. Write to the user in short, plain sentences. Lead with the next action.

Repository: `https://github.com/rakshanNagesh19205/deepend`
Marketplace and plugin: `deepend@deepend`

## Step 1. Check the computer

1. Find the operating system: run `uname -s`. `Darwin` is macOS, `Linux` is Linux. If the command fails, it is Windows.
2. On Windows, run `bash --version`. deepend needs Git Bash (part of Git for Windows). If bash is missing, ask the user to install Git for Windows from https://git-scm.com/download/win, then start this install again.
3. Run `claude --version`. deepend needs version 2.1.275 or later. If it is older, ask the user, then run `claude update`.
4. Tell the user in one line: "deepend uses your Claude plan (Pro or higher) for the course preparation and the tutor."

## Step 2. Python

deepend needs Python 3.10 or later. The plugin makes its own Python environment in `~/.deepend/runtime`, so nothing is installed into the system Python.

1. Run `uv --version`. If it works, go to Step 3. uv is the fastest way.
2. Else run `python3 --version` (on Windows: `python --version`). If it shows 3.10 or later, go to Step 3.
3. Else ask the user: "deepend needs Python 3.10 or later. May I install uv, a small Python manager?" If yes:
   - macOS and Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
   Then open a new terminal, or add `~/.local/bin` to PATH for this session, and run `uv --version` again.

## Step 3. Browser

This version reads YouTube and caption files. It needs no browser. Go to Step 4.
## Step 4. Install the plugin

1. Add the marketplace: `claude plugin marketplace add rakshanNagesh19205/deepend`
   - If it says the marketplace is already added, run `claude plugin marketplace update deepend`.
   - If it fails because the repository cannot be reached, clone it and add the folder instead:
     `git clone https://github.com/rakshanNagesh19205/deepend.git ~/.deepend/src`, then
     `claude plugin marketplace add ~/.deepend/src`
2. Install the plugin: `claude plugin install deepend@deepend`
   - If it says the plugin is already installed, run `claude plugin update deepend@deepend`.
3. Check it: run `claude plugin list --json`. Find the entry with `"id": "deepend@deepend"`. It must show `"enabled": true` and no `errors`. Keep its `installPath` for the next step.

## Step 5. Set up deepend's Python environment now

The first start takes 1 to 3 minutes. Do it now, so the user's first session starts fast.

1. Run `bash "<installPath>/bin/deepend" doctor`, with the `installPath` from Step 4. It prints "deepend: first run: setting up Python" and then the check list.
2. Fix every item marked ❌.
3. For each item marked ⚠️, tell the user in one line what it enables, and ask if they want it now:
   - **Notion portfolio (recommended, free):** notes, projects, and progress open on phone, laptop, and the web. Notion is free when you use it on your own. Run `claude mcp add --scope user --transport http notion https://mcp.notion.com/mcp`. The user signs in later with `/mcp` in Claude Code.
   - **Firecrawl account (recommended, free, no credit card):** deepend already reads free web pages with no account. A free account helps deepend find more of the good pages on big docs sites, and gives the user their own limit of 1,000 pages each month. Run `bash "<installPath>/bin/deepend" key firecrawl` in the background. Say: "A page opens on your computer. Paste your key there, not in this chat." Never ask for the key in the chat.
   - **GitHub portfolio:** one private repository for each finished project. Install the GitHub CLI (https://cli.github.com), then the user runs `gh auth login`.
   - **Workspace:** "not a deepend folder yet" is expected here. The user makes one in Step 7.
4. Run the doctor command again. It must end with "Ready."

## Step 5b. Status line in every session (optional)

The status line shows deepend's progress at the bottom of Claude Code. Each course folder has it already. To see it in every session, in any folder:

1. Ask: "Show deepend's progress at the bottom of every Claude Code session?"
2. After a yes, run `bash "<installPath>/bin/deepend" statusline --install`. If the user already has their own status line, it changes nothing and prints how to add deepend to it.

## Step 6. Clean up an older deepend (only if it exists)

Older versions of deepend were installed with pip and put commands into `~/deepend/.claude/commands/deepend/`. With the plugin, those copies would show every command twice.

1. If the folder `~/deepend/.claude/commands/deepend` exists, run `bash "<installPath>/bin/deepend" --home ~/deepend init --force`. It removes the old deepend copies that the plugin replaces: the commands, the deepend `CLAUDE.md`, the deepend entry in `.mcp.json`, and the old session hook. It points the status line at the new Python environment. Courses, notes, builds, `learner.md`, and `style.md` stay.
2. Older deepend kept all courses in one folder. Now each course has its own folder. If `~/deepend/courses` holds courses, ask: "Your older deepend folder holds <n> courses together. Give each course its own folder inside ~/deepend? Nothing is deleted. (Recommended)". After a yes, run `bash "<installPath>/bin/deepend" library split`.
3. If the user made a deepend course folder somewhere else (for example `~/courses/<name>` with a `.deepend-workspace` file), run `bash "<installPath>/bin/deepend" library adopt <that folder>`, so `/deepend:learn` lists it.
4. If the user's shell profile (`~/.zshrc` or `~/.bashrc`) has a line that adds an old deepend `.venv/bin` to PATH, tell the user that they can remove it.

## Step 7. Hand over

Tell the user, in this order:

1. "deepend is installed as a Claude Code plugin."
2. "Open Claude Code in any folder. Type `/deepend:add` and paste a course link to add a course. deepend keeps each course in its own folder in ~/deepend. You never change folders."
3. "Type `/deepend:learn` in any session: you see your courses, pick one, and continue right there."
4. "Progress shows in your browser, in the chat, and in the status line. `/deepend:help` lists all commands."
5. If this Claude Code session must use the plugin now, run `/reload-plugins`. A new session is simpler.

## Update and remove

| Task | Command |
|---|---|
| Update deepend | `claude plugin update deepend@deepend` (the next start sets up Python for the new version) |
| Remove deepend | `claude plugin uninstall deepend@deepend` |
| Remove the Python environmenttoo | Ask first, then delete `~/.deepend`. Course folders are not touched. |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/deepend:` commands do not show | Run `/reload-plugins`, or start a new session. Check `claude plugin list`. |
| The deepend MCP server failed to start | The first start may still be setting up Python. Wait 1 minute, then run `/mcp` and reconnect `deepend`. |
| "Python 3.10 or later is missing" | Do Step 2, then run the doctor command again. |
| `No module named 'deepend'` | Delete `~/.deepend/runtime`, then run the doctor command again. |
| Every command shows twice | An older copy exists. Do Step 6 for that folder. |
| Windows: `bash` not found | Install Git for Windows, then start a new terminal. |
| A course site shows a security check | Solve it yourself in the browser window that deepend opened. It is a normal browser. |
| A step stops with "usage limit" | That is the pace guard. Run the same command after the reset time that it prints. |
