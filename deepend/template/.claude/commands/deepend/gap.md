---
description: Turn quiz misses and repeated hints into small gap projects (about 30 minutes each).
argument-hint: "[project-id]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Project: $ARGUMENTS (if empty, the most recent quizzed project).

1. Call `get_progress`. Collect the gap concepts from `gap:*` events, plus any question that needed H3 or `skip`.
2. Group them. One gap project covers 1 or 2 concepts. Make at most 3 gap projects.
3. For each gap project, use `search_course` to find where the course teaches the concept. Write:
   - `spec_md`: same sections as a normal spec (What you build, Done when, Test inputs, Setup, First 3 steps, Concepts, Watch only if needed). The task must be DIFFERENT from the original project, so the learner applies the concept in a new situation. Follow `style.md`.
   - `solution_md`: reference approach, hint ladder, 2 quiz questions.
   - `checks`: same format as checks.json.
4. Call `add_gap_project` for each one.
5. Show the learner the list: ID, title, time estimate, concept.
6. Next action: `/deepend:learn <course> <first gap ID>`, or `/deepend:chaos` if the learner wants to finish the main project first.
