---
description: Finish a project. Explain-back, then update the knowledge base, the portfolio, and Notion.
argument-hint: "[project-id]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Project: $ARGUMENTS (if empty, the current project).

Use the scripts for every file update. They cost no tokens. Write text only where judgment is needed.

1. Confirm the project is at least `quizzed`. If not, say what is missing and stop.
2. Explain-back: ask the learner one question: "In 3 sentences, explain one design choice in your build and what would break without it." Grade it. If it is weak, ask one follow-up. Call `log_event(kind="explain:ok"` or `"explain:retry")`.
3. Knowledge base. For each project concept, run one command:
   `deepend kb add "<concept>" --course <course> --project <id> --my-words "<learner's words, 1 sentence>" --failure "<symptom> -> <cause> -> <fix>" --source "<lesson title> (<time>) <link>" --used "<project folder>"`
   - Leave out a flag when you have nothing new for it. Add one `--failure` per failure seen in checks, quiz, or chaos (run the command again for a second failure).
   - Never pass `--status`. A new note starts as `learning`, and a concept that is already `mastered` stays `mastered`. A concept becomes `mastered` only after a correct answer in a review on a later day (`/deepend:review`). Each new note gets its first review date: tomorrow.
4. Ask one question: "Anything else you want on the review list?" For each topic, run `deepend kb add "<topic>" --course <course>`.
5. Call `set_project_status(..., "done")`.
6. Portfolio. Ask once: "Push this project to its own private GitHub repository?" If yes, run `deepend publish <course> <id>`. If it stops on possible secrets, show the file list and help the learner remove them. Make a repository public only if the learner asks, with `--public`, after a reminder that course code may belong to the instructor.
7. Notion and local pages. Run `/deepend:sync`. It writes `progress.md` and `review.md` locally, and updates Notion when it is connected.
8. Notion offer. If no Notion MCP server is connected and the file `.notion-offered` does not exist (setup normally offers it), recommend it once, with the text from `/deepend:learn`, "Recommended add-ons". Then create `.notion-offered`.
9. Show: what the learner can now do (concrete), and the ideas that come back for a short review tomorrow.
10. Next action: `/deepend:learn` for the next project.
