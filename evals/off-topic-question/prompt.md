---
description: "A general question does not start the course."
tags: [smoke, negative]
model: sonnet
max_turns: 12
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

In SQL, what is the difference between a LEFT JOIN and an INNER JOIN? Two sentences.
