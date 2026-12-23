# 4. Content is YAML, and rules are data

**Why it came up.** Builders need to change behaviour as well as words, from inside the game, without being able to run code on the server.

**Decision.** Behaviour is composed of registered conditions and effects, each a small schema. The loader accepts short forms, such as a single rule where a list is expected.

**What follows.** Forms, validation and reference pages are generated from the same schemas. What can't be composed needs a new condition or effect in Python, which is a developer's job. That line is on purpose.
