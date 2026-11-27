---
description: "Add a new course: a topic to learn (for example langchain), a link (YouTube, free docs, a tutorial), a folder, or a ZIP. Makes the current folder a deepend workspace if needed. Guided setup with usage check and pace choice."
argument-hint: "[topic, link, folder, or zip]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Source: $ARGUMENTS

You guide the learner through setup. Ask one question at a time. Keep every message short. Use the
AskUserQuestion tool for choices when it is available. The learner should never need to run a command.

**Keep the learner in the loop.** Steps marked **[ASK]** are checkpoints. At a checkpoint, stop and wait for the
learner's answer. Never answer for the learner or pick an option for them, not even when permissions are
bypassed, when the learner seems away, or when you think you know the answer (for example from memory or an
earlier chat). Between checkpoints, say in one line what you do next. First message of this command:
"Setup has 8 short steps (about 5 minutes, plus the reading time). I ask you at each choice."

0. **Course folder.** Every course gets its own folder in the deepend library (default `~/deepend`). The import makes it for you, named after the course. You do not need to make a folder or move into one. The import prints `Course folder: <path>`. From then on, add `--home "<that path>"` to every deepend command for this course (estimate, pace, prepare, sync).
1. **Source.** If no source is given, ask for it: a topic to learn (for example "langchain"), a link (a YouTube video or playlist, free docs, or a tutorial), or a folder or ZIP of files (captions, transcripts, PDFs, slides, or ebooks).
   - A source with no `http` and no folder or file of that name is a **topic**. Go to step 1a.
1a. **Topic: find free sources [ASK].**
   - Say: "I look for free sources for <topic>. This takes about 1 minute and uses no Claude tokens." Run `deepend topic "<topic>"`.
   - Show the numbered list as it is printed, then add 1 line with your recommendation: the official docs plus at most 1 or 2 more (a video series or a tutorial). Explain why in 1 line. Say that every source in the list is free.
   - Ask which sources to use (AskUserQuestion with multiSelect when it is available). Then run `deepend topic "<topic>" --pick <numbers> --no-prepare` and go to step 3.
   - If the list is empty or Firecrawl is not available, say what deepend printed in 1 line, and ask for a link instead.
2. **Bring the course in** (no model calls):
   - A free web page (docs, a tutorial, a guide): run `deepend add "<url>" --no-prepare`. deepend reads the page and the lesson pages that it links to, up to 60 pages. Add `--also "<url>"` for each more source link. If it says "List page", offer topic mode for that topic.
   - A link that deepend cannot read (deepend says so): ask the learner to save the text or caption files into one folder, then run `deepend add "<that folder>" --no-prepare`.
   - YouTube URL, folder, or ZIP: run `deepend add "<source>" --no-prepare`.
   - Say in one line: "Progress shows in the status line at the bottom."
   - If it fails, show the cause and the fix in 2 lines.
3. **Confirm what came in.** One line: the course title, lectures, lectures with text, and auto-captioned count. If few lectures have text, say so and stop for a decision.
   - Web pages: show the "Source:" lines and the "Pages read" line as they are. If a source says "could not be read", say it in 1 line.
   - **Firecrawl account (recommended, free, one time).** For a topic or web pages only. If `deepend key firecrawl --status` says "not set" and the file `.firecrawl-offered` does not exist, say once: "Recommended: a free Firecrawl account. It is free, with no credit card, and takes 2 minutes. It helps deepend find more of the good pages on big docs sites, and it gives you your own free limit of 1,000 pages each month." Ask "Set it up now?". After a yes, say "A page opens on your computer. Paste your key there, not in this chat." Run `deepend key firecrawl` in the background, and wait for "Saved". Create the empty file `.firecrawl-offered`. Everything works without the account.
   - If the "Pages read" line says that the free Firecrawl credits are used up or that there were too many requests, say it in 1 line and offer the free account (the same text as above), even if it was offered before.
   - If the output has an "Access:" line, show it as is. If items are "Locked", say that the learner's account cannot open them (for example, past the free preview), so deepend did not read them, and that the projects use the rest.
4. **Cost and pace [ASK].** Run `deepend estimate <course> --json`. Show:
   - the plan usage now (5-hour and weekly percentages, and reset times), or "not seen yet",
   - the model calls needed now, about how long the reading takes, and that each project spec costs 1 more call later, during learning,
   - whether the cost per call is "measured on your plan" or "a careful default".
   Then ask the learner to choose a pace. Offer the 3 options from the JSON with their numbers. Put "Miserly" first and mark it "(Recommended)". If `weekly_guard` is true, say that the weekly usage is high and recommend Miserly only.
   If the 5-hour usage is 80% or more, say it plainly first: "Your 5-hour Claude window is <n>% used. It resets at <time>." Then add 2 options in front of the paces: "Wait until <time> (Recommended)" and "Start a small run now". If the learner chooses to wait, save the pace, finish steps 5 and 6, and stop before step 7 with: "Say 'start reading' after <time>."
   Save the choice: `deepend pace <course> <pace>`.
5. **Learner context [ASK]** (only if `learner_context` says learner.md is empty): ask 2 short questions, one at a time: "What is your role or field?" and "What do you want to do with this course?" If you already know something about the learner, show it as a suggestion and ask "Is this right?" Write only what the learner confirms into `learner.md`, and show the lines that you wrote. Also copy the file to `~/.deepend/learner.md`, so the next course starts with it.
6. **Notion portfolio (optional, recommended).**
   - If a Notion MCP server is connected **[ASK]**: ask "Make a dashboard for this course in your Notion? (Recommended)". Only after a yes, run `/deepend:sync`. It finds the "Deepend Learning" page or creates it, then adds this course's dashboard page inside it, with the Projects and Notes databases and the Review page. Say in one line: "Notion: <course> dashboard is ready inside Deepend Learning."
   - If Notion is not connected and the file `.notion-offered` does not exist: recommend it once. "Recommended: keep your project portfolio, notes, and progress in Notion. They then open everywhere: phone, laptop, and the web. Notion is free when you use it on your own. Setup takes 2 minutes: run `claude mcp add --scope user --transport http notion https://mcp.notion.com/mcp`, then `/mcp` and sign in. Then say 'sync'." Create the empty file `.notion-offered`. Everything works without Notion: progress stays in `progress.md` and `review.md`.
7. **Prepare [ASK].** Show a 4-line summary: the course and lectures, the model calls for this run, about how long it takes, and the plan usage now. Ask "Start reading now?". Only after a yes, run `deepend prepare <course>` in the background. Say: "Reading the lectures now. A progress page opens in your browser, and the status line shows it too. I tell you each milestone here. Ask me 'how is it going' at any time.""
   - When the learner asks, or when you reply for any other reason while it runs, run `deepend statusline` and give one line: how far it is, and the next thing that happens.
   - If the status line shows "no update" for more than 5 minutes, tell the learner at your next reply, with the cause if you know it (for example a full 5-hour window).
   When it ends, report one line:
   - "Ready" → "Course ready: <n> projects. Start with /deepend:learn."
   - "Stopped" because of the pace budget, a usage limit, or a call that took too long → say how far it got, why it stopped, and when it continues: "I continue after your 5-hour reset at <time>, or say 'continue now'."
8. **Start learning [ASK].** After a "Ready", ask: "Start the first project now?". After a yes, continue with `/deepend:learn <course>` in this session. Say in one line: "Next time, open Claude Code anywhere and type /deepend:learn."
9. End with one line: "Next: <action> (N minutes)." After a "Ready", run `/deepend:sync` again (with `--home`) if Notion is connected, so the dashboard shows the projects.
