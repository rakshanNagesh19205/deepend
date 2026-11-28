---
description: Get help when stuck. Tool and file questions get a direct answer. Course ideas get a hint, then a lesson pointer, then the answer. Type "skip" for the answer at once.
argument-hint: "<question or error> | skip"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Learner question: $ARGUMENTS

1. Find the current project: the deepend tool `get_progress` (the project with status in_progress). Read the files in its build folder that relate to the question. If there is an error message, read it exactly.
2. Call the deepend tool `search_course` with keywords from the question. Call `get_transcript` for the best hit if you need more context. Call `get_project(part="solution")` to find the matching hint ladder.
3. Decide the kind of question.
   - **A question about a tool, a file, a website, a button, or a setup error** (not a course concept): answer at once, in 3 numbered steps or fewer. Say where the button or the setting is. This is not a hint: do not use the ladder. Go to step 6 and log `help:tool`. A setup error is an install, an account, a version, a path, or a key problem.
   - **A question about a course concept:** use the hint ladder. An error that the project teaches is a concept, even when it looks like a setup error: if the cause or the fix is in the project's solution notes, its concepts, or its "Done when" list, use the ladder. Example: a webhook 404 from the test URL is a concept when the project teaches test and production URLs. Count earlier `hint:*` events for this same question in `get_progress`. First ask = H1, second = H2, third = H3. If the argument is `skip`, use H3.
4. The hint ladder:
   - H1: point clearly to the idea, in one or two short sentences, for example "The answer depends on when the model's training data ends." Never a riddle, and never a question back.
   - H2: point to the course lesson in plain words, for example "(course lesson 'Web search', 3:49)", with the link, and say what to look for there.
   - Before H3: if the learner has not tried yet, ask for one attempt: "Your best guess, in one sentence?" Then give H3.
   - H3: give the answer. Explain why it works in 3 sentences or fewer. Then give one similar small step that the learner does alone, without help.
   - `skip`: give H3 at once, then the similar small step.
5. If the course does not cover a fact, say so in one line, then answer from general knowledge and mark that fact "not from the course". If the cause is a transcript error (wrong name, wrong value), say so and give the corrected value with its source.
6. Call `log_event(kind="hint:H1|H2|H3"`, `"skip"`, or `"help:tool"`, detail = the question in 10 words or fewer).
7. Keep the whole reply at 150 words or fewer (H1 and H2: about 60 words). End with one line: "Next: <action> (N minutes)." The action takes 2 minutes or less.
