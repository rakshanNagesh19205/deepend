---
description: List every deepend command with what it does, and the best next step for you now.
argument-hint: ""
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Show this list exactly, then one line with the best next step. To find it, run `deepend brief --text`, or use what you know from this session. Never mention the brief or say where the next step came from:

| Command | What it does |
|---|---|
| `/deepend:add` | Add a course: a topic to learn (deepend finds free sources), a link, or your own files. It gets its own folder. Guided setup: import, cost and pace, then preparation. |
| `/deepend:feedback` | Report a problem or an idea. Builds a short report on your computer (no course text), and opens a GitHub issue only after you say yes. |
| `/deepend:courses` | List all your courses and pick one to continue here. |
| `/deepend:learn` | Start or continue. One module at a time: read a short lesson, build, check. |
| `/deepend:project` | Work on one whole project without the module plan. |
| `/deepend:ask` | A question from a reading page. The page writes it for you: select text, then "Ask about this". |
| `/deepend:review` | A short review of ideas from earlier days (3 to 5 questions). Ideas come back after 1, 3, 7, and 21 days. |
| `/deepend:stuck` | Help when stuck. Tool questions get a direct answer. Course ideas: a hint, a lesson pointer, then the answer. `skip` = answer now. |
| `/deepend:check` | Check your build against the "Done when" list. |
| `/deepend:quiz` | Five questions about your own build. Misses become gaps. |
| `/deepend:gap` | Small projects for the concepts you missed. |
| `/deepend:chaos` | Break a working copy of your build; you find and fix it. |
| `/deepend:done` | Finish a project: explain-back, notes, GitHub, Notion. |
| `/deepend:sync` | Update progress, review list, and Notion. |
| `/deepend:progress` | Projects, hints, quiz scores, gaps, concepts. |

Open Claude Code in any folder and type `/deepend:learn`: you see your courses and continue the one you pick.

You do not need commands for most things. Just say what you want ("I'm stuck on the webhook", "quiz me", "I'm done").
