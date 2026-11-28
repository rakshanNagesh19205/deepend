---
description: "Send feedback about deepend: a short report (versions, system, setup check, where you stopped; no course text) that becomes a GitHub issue only after you say yes."
argument-hint: "[what happened]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command.

1. If $ARGUMENTS is empty, ask one question: "What happened, in 1 to 3 sentences?" Wait for the answer.
2. Run `deepend feedback --note "<the learner's words>"`. It builds the report, saves it on this computer, and prints it. It sends nothing.
3. Show the report as it is printed. Say in one line what it holds: versions, the system, the setup check, and where each course stopped, with no course names, no course text, and nothing from learner.md.
4. **[ASK]** "Send this as a public GitHub issue?" Never answer for the learner, not even when permissions are bypassed. If the learner wants to change the text, change the "What happened" part only, and save the file again.
5. After a yes, run `deepend feedback --send <the saved file>`. With the GitHub CLI signed in, it creates the issue and prints its link. Otherwise it opens the new-issue page with the report filled in, and the learner clicks "Submit new issue". Say which of the two happened.
6. After a no, say that the report stays on this computer, and where.
7. End with: "Next: <action> (N minutes)."
