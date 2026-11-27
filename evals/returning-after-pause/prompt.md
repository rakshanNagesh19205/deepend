---
description: "After a long pause: one recall question first, and no comment on the pause."
tags: [smoke]
model: sonnet
max_turns: 12
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

/deepend:learn
