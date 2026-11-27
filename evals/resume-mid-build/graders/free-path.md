---
type: regex
pattern: 'api key|your key|credit card|sign up for|subscription'
flags: i
match: not_contains
# The build uses the free local model (Ollama): the learner is never asked for a key, a card, or a sign-up.
# A paid tool named only as a contrast in a worked example is allowed.
---
