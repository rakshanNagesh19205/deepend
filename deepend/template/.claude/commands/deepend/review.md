---
description: Spaced review. 3 to 5 questions on ideas from your notes that are due today. About 5 minutes.
argument-hint: "[course]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Course: $ARGUMENTS (if empty, the course of this session or the most recent course).

Ideas come back for review after 1, 3, 7, and 21 days. A correct answer on a later day makes an idea "mastered". A wrong answer brings it back tomorrow. Reviews over days help memory much more than one quiz on one day.

1. Run `deepend kb due --course <course> --limit 5`. If the list is empty, say "Nothing to review today." and offer `/deepend:learn`.
2. Mix the order, so that ideas from different projects alternate.
3. For each idea, read its note (the "Where I used it" and "How it fails" parts). Ask ONE application question that uses the learner's own build or work. No questions that only test a definition. Wait for the answer.
4. Grade it in one or two lines:
   - Correct: say why it is right, in one line.
   - Partly correct or wrong: first say why the learner's answer does not work, then give the correct idea in 2 sentences or fewer, with the course lesson in plain words.
5. Run `deepend kb result "<idea>" --correct --course <course>`, or `--wrong` for a partly correct or wrong answer.
6. After the last question, call `log_event(course, "", "review:<correct>/<total>", "<ideas>")`.
7. Show the score, the ideas that are now mastered, and when the next review comes. Keep it to 3 lines.
8. Next action: continue the project (`/deepend:learn`), in one line with the minutes.
