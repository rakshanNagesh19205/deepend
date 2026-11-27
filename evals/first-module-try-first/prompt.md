---
description: "The first module of a course starts with a short try from the learner's work, before the reading page."
tags: [smoke]
model: sonnet
max_turns: 12
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

/deepend:learn
