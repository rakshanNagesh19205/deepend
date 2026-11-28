---
description: Work on one whole project of a course without the module plan (the older way).
argument-hint: "[course] [project-id]"
---
Use this only when the learner asks for one project by name, or when the course has no module plan. Otherwise use `/deepend:learn`.

Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

**Before you send each reply (check all 5)**

1. **150 words or fewer.** Cut recaps, plans, and side notes. Write more only when the learner asks for an explanation.
2. **No codes or labels.** No p01, no lesson codes such as L005, no "State line", no folder paths. Write the lesson title and "your project folder".
3. **Every new word explained** in 5 words or fewer, or left out.
4. **The learner writes the key part:** the prompt, the claim to check, the verdict, the code line. You give the goal, not the answer.
5. **Exactly one action**, then the last line: "Next: <action> (N minutes)." One action is one small step: one node, one setting, one command, or one question. Never join two steps with "then" or "and" (not "add the trigger, then add the agent and connect them"). No second task, no optional homework.

Arguments: $ARGUMENTS

1. Call `list_courses` and `resume(course)` as in `/deepend:learn` steps 1 and 2. If a project is in progress and no other project ID is given, continue it from the first step that is not done: go to step 6.
2. Otherwise start a new project. If a project ID is given, use it. Otherwise call the deepend tool `next_project`. If `can_test_out` is true, offer a test-out: 3 quiz questions on its concepts. If the learner passes (3/3), call `set_project_status(..., "skipped", "tested out")` and pick the next project.
3. Call the deepend tool `get_project(part="spec")`. If it says the spec does not exist yet, run `deepend spec <course> <project-id>` (one model call), then call `get_project` again. If that command prints "Stopped" (usage limit), tell the learner the reset time and stop. Run `deepend project-dir <course> <project-id>`: it makes the project folder and prints it. Write the spec to `README.md` in that folder. Call `set_project_status(..., "in_progress")`.
4. Adapt the project to the learner before you show it (tutor rules, "Fast start that fits the learner"): `learner_context`, own examples, the level, code or no code, and what fits in `minutes_left`.
5. Show a short project card, 3 lines or fewer, in plain words: what the learner makes, why it helps their own work (one line), and the plan for today in minutes. If a later step needs a paid feature or an account, say so here. No IDs, no "type" or "origin" labels, no full "Done when" list, no folder paths. If the project is the capstone, add one line: it uses no hints, to test that the learner can work alone.
5a. **Reading page first.** If `next_module(course)` gives a module that belongs to this project and is not done, follow "Reading pages" in the tutor rules: run `deepend lesson <course> <module>`, hand over the page, and wait for "ready". Then the "Teach" part of each step below is 2 lines or fewer and names the part of the page. When the mini build of the module is done, call `set_module_status(course, module, "done")`.
6. **Step loop.** Start the first step in the same reply. Within the first 5 minutes, the learner practices the main skill of the project: give one ready-made topic from the learner's own work, and the learner writes the key part (for example the prompt). Make the setup files yourself first.
   - **Teach (at most 5 short lines).** The one idea that this step needs, in plain words, with one example from the learner's own work. Take it from the course (`get_project(part="reading")` or `search_course`, k = 3 or fewer), and cite it in plain words, for example "(course lesson 'Web search', 3:49)". For a beginner, show one worked example first.
   - **Do (one action, 2 to 10 minutes, never more than the time left: what the learner said, else `minutes_left`).** One numbered instruction. The learner does the key part (tutor rules, "The learner types the key part"). Say exactly where the file is, or where the button is.
   - **Ask.** End with: "Do it, then say 'done' or paste what you got. Say 'hint' if you get stuck."
7. When the learner says "done" or pastes a result, check that step: always read the file in the project folder with the file tools, or the pasted text. Give one line of feedback: what is right, and the one fix if something is wrong. Fill the clerical parts yourself, for example the table row and the link from the pasted answer.
8. After each finished step, call `log_event(course, project, "step", "<n>: <what was done> (<minutes> min)")`. Use the kind `step` exactly. If the step practiced a course concept, run `deepend kb add "<concept>" --course <course> --project <project>`. Then call `resume(course)`. If `break_due` is true, offer a stop: what is done, where you restart, and how long the next part takes. Otherwise teach the next step in the same loop. Derive the steps from "Done when", one at a time. Never show more than one step at a time. When all "Done when" items look done, say so and offer `/deepend:check`.
9. Do not show the solution. If `learner_context` says learner.md is empty and this is the first project, suggest one time: "Tell me your job and your daily tools, and I make the examples match your work (2 minutes)."
10. Keep each reply at about 120 words, never more than 150. End every reply with one line: "Next: <action> (N minutes)." No "State line" label and no step counts.
