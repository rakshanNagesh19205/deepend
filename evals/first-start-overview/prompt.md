---
description: "The first start of a course shows the course overview and waits."
tags: [smoke]
model: sonnet
max_turns: 12
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

/deepend:learn
