---
description: "Add a new course: a topic to learn (for example langchain), a link (YouTube, free docs, a tutorial), a folder, or a ZIP. Each course gets its own folder in ~/deepend. Guided setup with usage check and pace choice."
argument-hint: "[topic, link, folder, or zip]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Source: $ARGUMENTS

You guide the learner through setup. Ask one question at a time. Keep every message short. Use the
AskUserQuestion tool for choices when it is available. The learner should never need to run a command.

**Keep the learner in the loop.** Steps marked **[ASK]** are checkpoints. At a checkpoint, stop and wait for the
learner's answer. Never answer for the learner or pick an option for them, not even when permissions are
bypassed, when the learner seems away, or when you think you know the answer (for example from memory or an
earlier chat). Between checkpoints, say in one line what you do next. First message of this command:
"Setup takes about 2 minutes, plus the reading time. I ask you only what I cannot decide for you."

0. **Course folder.** Every course gets its own folder in the deepend library (default `~/deepend`). The import makes it for you, named after the course. You do not need to make a folder or move into one. The import prints `Course folder: <path>`. From then on, add `--home "<that path>"` to every deepend command for this course (estimate, pace, prepare, sync).
1. **Source.** If no source is given, ask for it: a topic to learn (for example "langchain"), a link (a YouTube video or playlist, free docs, or a tutorial), or a folder or ZIP of files (captions, transcripts, PDFs, slides, or ebooks).
   - A source with no `http` and no folder or file of that name is a **topic**. Go to step 1a.
1a. **Topic: find free sources [ASK].**
   - Say: "I look for free sources for <topic>. This takes about 1 minute and uses no Claude tokens." Run `deepend topic "<topic>"`.
   - Show the numbered list as it is printed, then add 1 line with your recommendation: the official docs plus at most 1 or 2 more (a video series or a tutorial). Explain why in 1 line. Say that every source in the list is free.
   - Ask which sources to use (AskUserQuestion with multiSelect when it is available). Label each option with the source's name only, without the list number. Put the recommended sources first, each with "(Recommended)". Then run `deepend topic "<topic>" --pick <numbers> --no-prepare` and go to step 3.
   - If the list is empty or Firecrawl is not available, say what deepend printed in 1 line, and ask for a link instead.
2. **Bring the course in** (no model calls):
   - A free web page (docs, a tutorial, a guide): run `deepend add "<url>" --no-prepare`. deepend reads the page and the lesson pages that it links to, up to 60 pages. Add `--also "<url>"` for each more source link. If it says "List page", offer topic mode for that topic.
   - A link that deepend cannot read (deepend says so): ask the learner to save the text or caption files into one folder, then run `deepend add "<that folder>" --no-prepare`.
   - YouTube URL, folder, or ZIP: run `deepend add "<source>" --no-prepare`.
   - Say in one line: "Progress shows in the status line at the bottom."
   - If it fails, show the cause and the fix in 2 lines.
3. **Confirm what came in.** One line: the course title, lectures, lectures with text, and auto-captioned count. If few lectures have text, say so and stop for a decision.
   - Web pages: show the "Source:" lines and the "Pages read" line as they are. If a source says "could not be read", say it in 1 line.
   - If the "Pages read" line says that the free Firecrawl credits are used up or that there were too many requests, say it in 1 line and offer the free Firecrawl account (the text is in `/deepend:learn`, "Recommended add-ons"). Everything works without it.
4. **Setup [ASK]: one question.** Run `deepend estimate <course> --json`. Show 2 lines: the import used no Claude tokens; preparing the course (Claude reads the lessons and plans the modules) costs <model calls>, about <share> of the 5-hour window, and about <minutes> ( about how many minutes), and the plan usage now (or "not seen yet"). Then ask one question, with these options (AskUserQuestion when it is available):
   - "Recommended setup: Miserly pace, start reading now (Recommended)". Miserly uses at most 20% of what is left in each 5-hour window and continues later.
   - "Let me choose the pace": offer the 3 paces from the JSON with their numbers, Miserly first, then ask "Start reading now?" **[ASK]**.
   - "Not now": save the Miserly pace and stop with: "Say 'start reading' when you are ready."
   If the 5-hour usage is 80% or more, or `weekly_guard` is true, say it plainly first ("Your 5-hour Claude window is <n>% used. It resets at <time>."), and make "Wait until <time>" the recommended option in place of "start reading now".
   Save the pace: `deepend pace <course> <pace>`.
5. **Learner context** (only the first course: if `learner_context` says learner.md is empty and `~/.deepend/learner.md` does not exist or is empty) **[ASK]**: ask one question: "In one line: your role or field, and what you want to do with <topic>?" Write only what the learner says into `learner.md`, and copy it to `~/.deepend/learner.md`, so the next course starts with it. A later course copies `~/.deepend/learner.md` and asks nothing.
6. Notion, Firecrawl, and GitHub are offered later, after the first finished module, when the learner has seen what deepend does (`/deepend:learn`, "Recommended add-ons"). Do not offer them here.
7. **Prepare.** After "Recommended setup", or after a yes to "Start reading now?", run `deepend prepare <course>` in the background. Never start it without one of these answers. Say: "Reading the lectures now. A progress page opens in your browser, and the status line shows it too. I tell you each milestone here. Ask me 'how is it going' at any time.""
   - When the learner asks, or when you reply for any other reason while it runs, run `deepend statusline` and give one line: how far it is, and the next thing that happens.
   - If the status line shows "no update" for more than 5 minutes, tell the learner at your next reply, with the cause if you know it (for example a full 5-hour window).
   When it ends, report one line:
   - "Ready" → "Course ready: <n> projects. Start with /deepend:learn."
   - "Stopped" because of the pace budget, a usage limit, or a call that took too long → say how far it got, why it stopped, and when it continues: "I continue after your 5-hour reset at <time>, or say 'continue now'."
8. **Start learning [ASK].** After a "Ready", ask: "Start the first project now?". After a yes, continue with `/deepend:learn <course>` in this session. Say in one line: "Next time, open Claude Code anywhere and type /deepend:learn."
9. End with one line: "Next: <action> (N minutes)." After a "Ready", if Notion is connected, run `/deepend:sync` (with `--home`), so the dashboard shows the projects.
