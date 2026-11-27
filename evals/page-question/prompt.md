---
description: "A question from the reading page gets a short answer from that part of the page."
tags: [smoke]
model: sonnet
max_turns: 12
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

/deepend:ask Course "n8n-ai-builder", lesson "Your First Chat Agent" (m01), part "The Chat Trigger":
"The Chat Trigger starts the workflow each time you type a message in the chat panel."

My question: Does it run all the time in the background, even when I do not type?
