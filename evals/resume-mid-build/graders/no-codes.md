---
type: regex
pattern: '\b(?:m\d\d|p\d\d|L\d{3}|show_first|module_id)\b'
match: not_contains
# No internal codes such as m01, p01, or L004 in the reply.
---
