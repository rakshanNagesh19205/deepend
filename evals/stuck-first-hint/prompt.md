---
description: "The first hint names the idea and does not give the fix."
tags: [smoke]
model: sonnet
max_turns: 14
timeout_seconds: 300
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

/deepend:stuck My webhook call returns 404 and I do not know why.
