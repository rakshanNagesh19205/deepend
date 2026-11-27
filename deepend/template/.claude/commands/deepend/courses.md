---
description: "List all your courses, newest first, and pick one to continue in this session."
argument-hint: "[course name]"
---
Arguments: $ARGUMENTS

1. Call the deepend tool `list_courses`. Show the courses as a short numbered list: title, projects done, and last used, newest first.
2. Ask which course to continue (AskUserQuestion with up to 4 courses). Wait for the answer.
3. Continue with `/deepend:learn <course>` in this session. Do not open a new window.
