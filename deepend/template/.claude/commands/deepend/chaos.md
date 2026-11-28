---
description: Chaos mode. Copies your working build and breaks it in a hidden way. You find and fix the fault.
argument-hint: "[project-id] [easy|medium|hard]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Arguments: $ARGUMENTS (project defaults to the most recent built or quizzed project; level defaults to medium).

1. Run `deepend chaos <course> <project-id>`. It copies the build (without .git, node_modules, .venv) and prints the path of the copy. Work only in that copy.
2. Pick faults from the "fault ideas" in `get_project(part="solution")`, or design your own that match the project concepts. Easy = 1 fault, medium = 2, hard = 3 with a misleading symptom.
   For a `scenario` project, the fault is a changed situation: a new constraint, a stakeholder who objects, or a fact that turns out wrong. The learner revises the artifact.
   For an `analysis` project, the fault is in the data or the query: duplicate rows, a wrong join, a unit change, or missing values.
   Good faults for a `build` project look like real failures: an expired or wrong credential reference, a changed field name, a wrong data type, a removed retry, a node or function connected in the wrong order, an off-by-one, a missing environment variable.
3. Change the copy. Do not tell the learner what you changed.
4. Add the faults to the `faults` list in `.deepend-chaos.json` inside the copy (fault, file, original, changed, symptom). Tell the learner not to open it.
5. Tell the learner only the symptom, as a user would report it ("The reply email is empty since this morning.").
6. Call `log_event(kind="chaos:start", detail="<n> faults, level")`.
7. When the learner says it is fixed: run the checks on the copy (same as `/deepend:check`). Compare with `.deepend-chaos.json`. If all faults are fixed, call `log_event(kind="chaos:fixed")` and `set_project_status(..., "chaos_passed")`.
8. During chaos, `/deepend:stuck` works as usual. Each hint counts against the run.
9. Next action after a pass: `/deepend:done`.
