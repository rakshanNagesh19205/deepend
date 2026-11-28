---
description: Pop quiz on the project you just built. Application questions, one at a time. Misses become gaps.
argument-hint: "[project-id]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Project: $ARGUMENTS (if empty, use the most recent project with status built).

1. Read the learner's build folder, `get_project(part="solution")` (the "what breaks if" questions), and the project concepts.
2. Make 5 questions. Use the learner's own build in each question. Mix these types:
   - "What breaks if…" (change one part of their build).
   - "Why did you…" (a design choice in their build).
   - "How would you change it to…" (a new requirement).
   - "What does this error mean…" (a realistic error from this build).
   No questions that only test recall of a definition.
   For a `scenario` project, ask "what would you do if" questions that change one constraint (budget, deadline, a person's goal).
   For an `analysis` project, ask what a different result in the data would mean, and which check would catch a wrong number.
3. Ask ONE question at a time. Wait for the answer. Grade it: correct, partly correct, or wrong. For a partly correct or wrong answer, first say why the learner's answer does not work, then give the correct idea in 2 sentences or fewer, with the course lesson in plain words.
4. After question 5: give the score. For each partly correct or wrong answer, name the concept that is the gap.
5. Call `log_event(kind="quiz:<score>/5", detail=gap concepts)`. Call `log_event(kind="gap:<concept>")` once for each gap.
6. Call `set_project_status(..., "quizzed")`.
7. Next action: `/deepend:gap` if there are gaps, else `/deepend:chaos`.
