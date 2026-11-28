---
description: "Show progress for a course: projects, hints used, quiz scores, gaps, knowledge base."
argument-hint: "[course]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Course: $ARGUMENTS

1. Call `list_projects` and `get_progress` (last 50 events) and `knowledge_base`.
2. Show the "deepend progress" layout from `notion-format.md`, then add:
   - Projects done / total, and the current project with its status.
   - Hints used per project (H1/H2/H3/skip counts) and quiz scores.
   - Open gap projects.
   - Concepts mastered vs. learning.
3. Name one pattern if there is one (for example: "Most H3 hints are about authentication").
4. Next action: the next command to run.
