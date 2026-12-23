# 18. A world is a folder of its own

**Why it came up.** Inkwold is to be installed with one command and used without its source. Until then a game had to be put inside the engine's own `games/` folder, where an update would have written over it.

**Decision.** A world is a folder anywhere, marked by an `inkwold.toml`. It is still imported as `games.<name>`, so the same code works as an example and as somebody's own. A name is looked for where you are, then among worlds opened before, then among the examples. Copying one rewrites its imports and its name, and nothing else. Installed examples can't be built in, and are saved in a folder of the person's.

**What follows.** Updating and removing Inkwold can't cost anybody their work. Two worlds with one name can't be open in the same process, which nothing needs. The list of worlds is a convenience that can be lost. In a copy of the source, the examples can still be edited in place, because that is how they are written.
