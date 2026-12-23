# Working on Inkwold

Read `BRIEF.md` for what this is meant to be, and `STATUS.md` for where it is. `docs/architecture.md` explains
the design.

## Commands

```sh
uv sync
uv run python -m tools.check
uv run python -m tools.check tests
uv run inkwold serve long_ebb
uv run inkwold check
uv run pytest tests/test_install.py
uv run python -m tools.reference
./accept
```

`tools.check` runs formatting, linting, types, boundaries, content and the fast tests side by side. Name one
to run it alone. `tools.reference` regenerates `docs/reference`, which is needed after changing any command,
schema, rule or the API. `test_install` runs this computer's installer into a scratch folder. `./accept` is the definition of done.

## Boundaries

- `engine/` imports no game and uses no genre words.
- `games/_starter/` is what `inkwold init` copies. Keep it small enough to read in ten minutes.
- `games/<name>/` imports only `engine.api` from the engine, and no other game.
- `content/` is YAML only. If content can't express something, add a condition or effect.
- The world changes only inside `Simulation.apply`. Use `world.rng` and `world.tick`, never `random` or the clock.

## Conventions

- Write the failing test first. Play what you changed, in a browser, before calling it done.
- Commands emit events. Narrators write the words.
- State that must survive a restart is a component of plain data.
- Every mechanic, command, content type, rule and field needs its explanation. Tests fail without it.
- Text for players is plain and short, in the second person, and never blames them.
- Never weaken a test or stub a feature to get a pass.
- Commit in small steps, each of which runs.
