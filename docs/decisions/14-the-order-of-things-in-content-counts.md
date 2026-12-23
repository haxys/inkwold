# 14. The order of things in content counts

**Why it came up.** YAML calls a mapping unordered, but a room's exits are read in the order they are written, and the tide carries people out by the first that will do. Swapping two lines changed the world, and a recording made across the swap no longer replayed.

**Decision.** A change of order is a change of content. It is published as an input like any other.

**What follows.** Tidying a file by hand reloads what was tidied. Rules may rely on the order an author wrote.
