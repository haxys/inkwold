# Brief: a modern MUD engine, and the games that prove it

Build a complete, playable, multiplayer text world in Python, on an engine that
other games can reuse. Ask what a shared text world would look like if it were
invented today, on modern hardware, for players who have never heard of a MUD.
Don't recreate Diku, LP or Evennia.

You own the design. This brief sets outcomes and constraints; how you meet them
is your call. Where it leaves something open, decide, record it, and continue.

## Outcomes

**Players** open a browser and are doing something interesting within two
minutes, with no manual. They can also connect with a plain terminal client.

**Builders** with the right permission extend the world from inside it, live,
without writing Python or restarting the server.

**Developers** create a new game by adding a package, without editing the engine.

## Architecture constraints

- Three layers, with dependencies pointing one way:
  - `engine/`: genre-neutral. No combat, hit points, classes, gold or fantasy
    vocabulary.
  - `games/<name>/`: Python mechanics plugged in through the engine's public API.
  - `games/<name>/content/`: human-readable text files for rooms, NPCs, items,
    quests, dialogue, help topics and so on.
- Enforce these boundaries with an automated import check, not by convention.
- Ship two games. The flagship is full-sized. The second is small and in a very
  different genre, with no combat. If it needs an engine change, the abstraction
  was wrong: fix the abstraction, don't add a special case.
- Keep authored definitions (text files, under version control) separate from
  live state (database). Editing a definition has clear, documented effects on
  instances that already exist.
- Content files contain data, never executable code. Builders get expressive
  behavior by composing triggers, conditions and effects that Python registers.
- Validate content against schemas. Errors name the file, the location and a
  likely fix. One bad file never takes down a running world.
- The simulation emits structured, semantic events. Each client renders them its
  own way; game logic never formats output for a particular client.
- Randomness and time are injected, so any session can be replayed exactly.

## What should make it feel modern

These are required:

- A polished browser client, with a live map, contextual actions, clickable
  entities, command completion and history. Fully usable by keyboard and screen
  reader. Make visuals look better than a default template: give it a
  considered identity.
- A forgiving parser. It handles natural phrasing, resolves ambiguity by asking,
  and suggests what the player probably meant.
- A world that runs without players: NPCs with needs, schedules, memory and
  relationships, whose actions have consequences players can discover.
- Reconnecting resumes exactly where the player left off.
- Observability: structured logs, metrics, and an in-game admin view.

Then invent at least three signature systems that would have been impractical in
the 1990s and that change how the game *plays*. Directions to consider, not a
checklist: rumors that spread and distort between NPCs; an economy driven by
real production; rewindable or branching scenes; perception that differs by
character; player-made institutions with enforceable rules. Prefer a few deep
systems that interact over many shallow ones.

Language-model NPC dialogue may be included as an optional adapter, off by
default. The game must be complete and good without it. Model output is
untrusted: it can supply words or choose from permitted actions, but never
changes state directly.

## In-game creation tools

- Create, edit, clone, link, search and delete every content type in-game,
  through both commands and guided forms. Generate the forms from the schemas,
  so a new content type gets an editor without extra work.
- Edits go through draft, preview, validate, diff and publish, with undo,
  history and author attribution.
- Published edits write back to the same text files, preserving comments and
  formatting. Edits on disk hot-reload into the running world. Detect conflicts
  between the two; never silently overwrite.
- Permissions are scoped by area and role.
- Builders can playtest a draft privately before anyone else sees it.

## Documentation

- `docs/`: player guide, builder guide with a worked tutorial, "make a new game"
  guide, architecture overview, operations guide, and short decision records.
- In-game help is searchable and context-aware, covers every command and
  mechanic, and includes a playable tutorial.
- Keep one source for each fact. Generate command, schema and API references
  from code. The test suite fails when a command, content type or mechanic has
  no help, or when an example in the docs doesn't run.

## Engineering standards

- Current stable Python, fully typed, strict type checking, linted, formatted,
  with locked dependencies. Check current library documentation instead of
  relying on memory.
- Test first: write a failing test for the behavior, make it pass, refactor. Use
  property-based tests for the parser, content round-trips and state invariants,
  and end-to-end tests that play the game through real client connections.
- Apply SOLID, DRY and domain-driven design as judgment, not decoration. Name
  things in the domain's language. Use a design pattern when it removes a
  problem you actually have. Three similar lines beat a premature abstraction.
- Set performance budgets early for concurrent players, active NPCs and command
  latency. Record them with the hardware used, and test them with simulated
  players.
- Security: modern password hashing, rate limits, input limits, safe parsing,
  output escaping in the browser, least privilege. Bind to localhost by default.

## How to work

- Work only inside this directory. Initialize git here and commit in small,
  coherent steps. Don't push, publish or deploy.
- Before you start, say in a sentence or two what you plan to do. Give a short
  update when you begin a major part, change the plan or launch something slow.
- Begin with a thin vertical slice: two browser players in one room who can
  talk, one builder edit that persists to disk, all tested. Then widen it,
  keeping the game runnable at every commit.
- Work in cycles: pick the most valuable gap, build it, play it, fix what felt
  wrong, commit. Playing means connecting as a client and reading the output as
  a player would. Look at browser screenshots too.
- Keep `CLAUDE.md` short: commands, conventions, boundaries. Keep `STATUS.md`
  current with what works, what's next and known problems. Re-read this brief
  and `STATUS.md` after any context compaction or resume.
- Use subagents for independent work with clear interfaces. Settle the engine's
  public API yourself first. Treat other agents' objections as claims to check,
  not orders.
- Keep the fast test suite under a minute, splitting and parallelizing as needed.
  Run affected tests while working and the full suite before each milestone.
- Don't stop to ask about design choices or whether to continue. Stop only for
  something irreversible outside this directory, or for a credential or purchase.
- Never weaken a test, skip a check or stub a feature to appear finished. Report
  what is incomplete plainly.

## Definition of done

Create one command, `./accept`, that runs every automated check below and prints
a pass/fail line with evidence for each:

1. Formatting, linting, strict typing, import boundaries and all tests pass.
2. A fresh checkout installs and starts using only the README's instructions.
3. The flagship has at least 60 handcrafted rooms, 25 distinct NPCs, 60 items
   and 8 quests with meaningful choices. A scripted player completes the
   tutorial and one full storyline.
4. The second game is playable from start to finish with no engine changes made
   for it alone.
5. A scripted builder creates an area, NPC, item and quest in-game, publishes
   them, and a second player completes that quest. All of it survives a restart.
6. A scripted session replays to an identical final state.
7. A 30-minute load run at the performance budget has no unhandled errors or
   steady memory growth. This can be a separate mode of the command.
8. Documentation coverage and executable-example checks pass.

Then run a final review as a workflow with fresh-context reviewers who did not
write the code: a new player, a first-time builder, a developer starting a third
game, a security reviewer and an architecture reviewer. Each one uses the running
system, not just the source. Verify their findings, fix every confirmed serious
problem, and rerun `./accept`.

Finish with a short report: how to run it, what you invented and why, measured
performance, and known limitations.