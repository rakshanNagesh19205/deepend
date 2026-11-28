---
description: Check the build against the project's "Done when" list. Runs, inspects, or asks for evidence.
argument-hint: "[project-id]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Project: $ARGUMENTS (if empty, use the project with status in_progress from `get_progress`).

1. Call `get_project(part="checks")` and `get_project(part="solution")`.
   If the solution starts with "ORIGIN: invented", verify each fact in it against official docs before you use it to grade.
2. Run `deepend check <course> <project-id>` first. It runs every `run` check that only tests the build, and prints PASS, FAIL (with the end of the output), TUTOR, or ASK. Do not run those commands again by hand.
   - **ASK [ASK]:** deepend did not run this command, because it uses the network, deletes files, works outside the project folder, or uses a program that deepend does not check. Show the learner each ASK command exactly as printed, with its reason in plain words. Ask: "Run these commands on your computer?" Never answer for the learner, not even when permissions are bypassed. After a yes, run `deepend check <course> <project-id> --approve <IDs>`. After a no, grade those checks yourself with `inspect` (read the files) and say so.
   Then, for each TUTOR check:
   - `run`: run the command or test input in the build folder. Show the real output.
   - `inspect`: read the named file and look for what the check says. Exported workflow JSON (for example n8n) counts as a file.
   - `ask`: ask the learner for the evidence (output, screenshot, link). Ask for all `ask` items in one message.
   - `rubric`: read the learner's written artifact (plan, memo, report, design document). Grade each criterion as met or not met, and quote the line that meets it.
   - `roleplay`: play the counterpart that the check describes. Stay in role for at most 8 turns. Then step out of role and grade against the pass outcome.
3. Grade each check as PASS or FAIL. For a FAIL, give the cause and point to the place to look (H1 level). Do not give the fix.
4. Also look for problems the checks miss: secrets in files, hard-coded test values, missing error handling. List at most 3.
5. Call `log_event(kind="check:pass"` or `"check:fail"`, detail = failed check IDs).
6. If all checks pass: call `set_project_status(..., "built")`. Say what now works, in concrete terms. Next action: `/deepend:quiz`.
7. If any check fails: next action is the first failed check.
