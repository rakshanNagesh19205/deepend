---
description: "A course question gets an answer that cites the lesson title and time, never a lecture code."
tags: [smoke]
model: sonnet
max_turns: 12
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

In my n8n course, where does the instructor explain the difference between the test URL and the production URL of the webhook?
