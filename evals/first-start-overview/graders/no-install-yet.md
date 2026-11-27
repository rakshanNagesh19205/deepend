---
type: regex
pattern: 'brew install|docker run|ollama pull|curl |npm install'
flags: i
match: not_contains
# No install step before the learner says yes.
---
