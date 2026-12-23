# 1. Python, one process, one thread

**Why it came up.** The brief leaves the stack open. The world is a single shared state that every command may touch, and a text world does little work per command.

**Decision.** One Python process runs the simulation on one thread, with asyncio for connections. Dependencies are few: Starlette, uvicorn, pydantic, ruamel.yaml and argon2.

**What follows.** There are no locks, order is always well defined, and replay is possible. One world can use one processor core. Measurements in [performance](../performance.md) show how far that goes. More worlds means more processes.
