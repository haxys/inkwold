# Architecture

## Three layers

```text
content   games/<name>/content/   YAML. What the world says and holds. Never code.
game      games/<name>/           Python. What is special about this world.
engine    engine/                 Python. What any text world needs. Knows no game.
```

A game imports only `engine.api`, and never another game. The engine imports no game and contains no
genre words. `tools/boundaries.py` checks all of it on every test run.

## Inside the engine

```text
server/    connections, accounts, the clock, the web page and terminal, the build and admin commands
   |
studio/    drafts, publishing, forms, undo            (the creation tools)
   |
store.py   the SQLite file: accounts, journal, checkpoints, drafts, revisions
replay.py  recordings
   |
inputs.py        everything that can reach a world from outside
simulation.py    apply(Input) -> what each player reads
   |
play/      parser, movement, conversation, quests, NPC lives, narration
   |
world/     entities, components, events, the world itself
   |
content/   definitions, conditions and effects, loading and validation
```

`worlds.py` and `cli.py` sit above all of that. They find a world's folder, copy it, and open it.

Each layer imports only those below it, and `tools/boundaries.py` checks that too. A layer may still name a
type from above in an annotation. Two parts stand outside the order. `game/` is where everything is
plugged together: a `Game` holds the registries that the engine and a game package both add to. `api.py`
passes on what a game may use.

## Inside a game

A game is a package whose `__init__.py` makes a `Game` and installs its parts. Each part, such as
`games/long_ebb/rumor/` or `games/cairnhold/shadow.py`, holds one mechanic: its components, events,
commands and rules, and an `install(game)` that registers them. A part too large to read in one sitting is a
folder, and its modules are named for what they do. `games/_starter` is the smallest example.

The game reaches the engine in three ways, all through `engine.api`:

- It **adds** things to its `Game`: `add_command`, `add_condition`, `add_event`, `add_panel` and so on.
- It is **handed** things: a `Turn` when someone types a command, a `RuleContext` in a rule, a `View` in a
  narrator, and the `World` everywhere.
- It **calls** functions for what many games do: `relocate`, `begin_task`, `show_sheet`.

What the engine keeps for itself on those objects is out of bounds too: the boundary check refuses private names,
and `entities`, `parts`, `rules` and `serial`, for each of which there is a method that keeps its promises.

## What happens when you type something

1. A client sends a line over its WebSocket, or a terminal connection. `server/session.py` limits the rate
   and decides whether the command belongs to the connection (`build`, `admin`, `quit`) or to the world.
2. A world command becomes a `Say` input. The host writes it to the journal and hands it to the
   simulation.
3. `Simulation.apply` parses it. The parser tries each command's forms, and slots such as `{thing}`
   resolve words to entities. If it is unsure it asks, and the next line can answer.
4. The command changes the world and **emits events**: `Taken`, `Moved`, `Said`.
5. For each player who can perceive an event, a **narrator** turns it into a line for them. "You take the
   bell" and "Ada takes the bell" are one event.
6. Handlers react: NPCs remember, triggers fire, quests advance. They may emit more events.
7. The host sends the lines at once, and soon after a view of what changed on screen.

Text, therefore, is made last. Everything that happens is a typed event first, and lines are made of typed
spans, so a client can make a name clickable without guessing.

## Time

One tick is one step of the world, about a second of real time. A game says how many make a minute on its
clock: one in most, four in Cairnhold. What people do, such as a swing, is counted in ticks. What the world
does, such as opening hours or a wolf coming back, is counted in minutes. Each tick is an input like any other. Systems run in the order they were registered, every so many ticks. NPCs decide what to
do by their routine and their needs whether or not anyone is there.

## Why it can be replayed

The world changes only in `Simulation.apply`, one input at a time. Randomness comes from one seeded
generator whose state is part of the snapshot. Nothing reads the clock. So a snapshot and a list of inputs
give the same end state every time. That one property provides:

- **Recovery.** The journal holds the inputs since the last checkpoint. On start they are replayed.
- **Replay.** `inkwold serve --record file` and `inkwold replay file` compare digests of the final state.
- **Playtests.** A builder's private world is a second simulation with their drafts in it.

Changes to content are inputs too, so a recording made across a publication still replays.

Looking is kept apart from changing. While a screen is drawn or a word is completed, the world lends out
spare dice and empty components and keeps neither, and refuses changes to flags. Python code that sets out to
change something else while looking still can, and then a replay says where the two worlds differ.

## When something goes wrong

Each part of the rules runs by itself: a command, a reaction, a scheduled job, a system, a narrator,
a condition, a panel. If one raises an error it is logged and counted, and the rest go on. A condition that
fails counts as false, and a panel that fails is left out. What it had already changed stays
changed, and the same happens on replay, so a faulty rule can neither stop the clock nor prevent a restart.
If the clock itself ever stops, `/health` says so.

## State

An entity is an id, a kind, a place, the id of its definition, and components. Definitions are never copied
into entities, which is why an edited description shows at once. World-wide state, such as the tide or the
laws, is a component on one special entity.

A checkpoint writes only the entities that differ from how they were at the last one, so a world full of people who
are asleep costs little to save.

SQLite holds accounts and which characters are theirs, the journal, checkpoints, transcripts, drafts, the revision history and the audit
log. Content stays in YAML files, because people want to read, diff and version it.

## Content

A content type is a pydantic model with a file name. From that one schema come validation, `build` commands,
the browser form, the terminal wizard and the [reference](reference/content.md). Conditions and effects are
small models too, registered by name. They are data, so a builder can never run code.

Publishing checks a builder's drafts against everything else, writes the YAML back with its comments
intact, records a revision, and gives the simulation a `Publish` input. A watcher does the same for files
edited by hand. If a file is broken, the last good version stays live and administrators are told.

## Clients

The browser client is plain modules without a build step. The server sends it lines, a view (map, people,
panels, choices), completions and forms. It holds no rules of its own. The terminal client gets the same
messages, rendered as text. Either can drop at any moment: lines are numbered, and a returning client is
sent the ones it missed.

## Tests

| | |
| --- | --- |
| `test_content`, `test_play` | The engine on a tiny test world, `tests/bench` |
| `test_determinism` | Properties of random sessions: replay, save and load, invariants |
| `test_groups`, `test_group_bank`, `test_mail`, `test_trades`, `test_property`, `test_factions`, `test_contests`, `test_projects`, `test_farewell` | What players do together, on a second small world, `tests/fair` |
| `test_studio`, `test_service` | Creation tools and real connections |
| `test_long_ebb`, `test_long_ebb_stories`, `test_dead_air`, `test_cairnhold*` | The games, played to every ending |
| `test_api`, `test_boundaries` | How a game reaches the engine, and that none goes around |
| `test_bodies`, `test_errands` | What games ask the engine for, on a beach and in a post office |
| `test_docs` | Everything these pages show, run as written |
| `test_browser` | The client in a real browser: keyboard only, contrast, accessible names |
