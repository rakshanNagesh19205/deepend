---
description: "After 'ready', the tutor moves the module to the build and gives one action."
tags: [smoke]
runs: 3
model: sonnet
max_turns: 12
timeout_seconds: 240
allowed_tools: [Read, Glob, Grep, Skill]
env:
  EVAL_DEEPEND_SKIP_BRIEF: "1"
---

I finished the reading page for Your First Chat Agent in my n8n course. ready
