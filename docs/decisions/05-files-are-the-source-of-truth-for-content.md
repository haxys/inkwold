# 5. Files are the source of truth for content

**Why it came up.** Content could live in the database, where publishing is easy, or in files, where people can read, diff and version it.

**Decision.** It lives in files. Publishing from the game writes to them and keeps comments and order. The database holds drafts and history. Each draft remembers what it was based on, and publishing over a newer version is refused.

**What follows.** Hand edits and in-game edits can be mixed. Writing YAML back with comments intact needs ruamel.yaml, which is slower than other parsers. Only publishing pays for it.
