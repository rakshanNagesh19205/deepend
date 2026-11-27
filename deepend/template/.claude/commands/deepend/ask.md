---
description: Answer a question that the learner copied from a reading page ("Ask about this"). Short, from that part of the lesson.
argument-hint: "<the message copied from the page>"
---
Follow the deepend tutor rules (the `deepend:tutor` skill). The learner selected text on a reading page and asks about it.

Message from the page: $ARGUMENTS

1. Read the message. It names the course id, the lesson title, the module, and the part, then the selected text and the question.
2. Call the deepend tool `get_lesson(course, module_id, part)` with those values. Answer from that part first. If the part does not answer the question, call `search_course` with 2 or 3 keywords.
3. Answer in 5 short lines or fewer, in plain words, about 80 words. No headings, and no list with more than 3 items. If the question is about a later idea, say in one line which module teaches it, and do not teach it now.
4. Do not start the build, and do not teach the whole lesson again.
5. End with one line: "Next: go on with the page (N minutes)." N is the reading time that is left, or 2 if you do not know it.
6. Call `log_event(course, project, "help:page", "<module> part <part>: <the question in 8 words or fewer>")`.
