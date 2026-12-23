"""Recording a session and playing it back to an identical final state.

A recording is a JSON-lines file holding the content, the starting snapshot, every input,
and the digest of the state at the end. It needs nothing else, so it can be replayed after
the content on disk has moved on.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from engine.content.contentset import Change, ContentSet
from engine.game import Game, load_game
from engine.inputs import INPUTS, Input
from engine.simulation import Simulation


class Recorder:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A line at a time, so that a crash leaves everything up to its cause.
        self._file: IO[str] = path.open("w", encoding="utf-8", newline="\n", buffering=1)

    def _write(self, record: dict[str, Any]) -> None:
        self._file.write(json.dumps(record, ensure_ascii=False) + "\n")

    def begin(self, simulation: Simulation) -> None:
        world = simulation.world
        entries = [[e.type, e.id, e.raw] for _, e in sorted(world.content.entries.items())]
        self._write(
            {"game": simulation.game.name, "content": entries, "snapshot": world.snapshot()}
        )

    def write(self, item: Input) -> None:
        self._file.write(item.model_dump_json() + "\n")

    def end(self, simulation: Simulation) -> None:
        world = simulation.world
        self._write({"digest": world.digest(), "tick": world.tick, "parts": world.digests()})
        self._file.close()


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a replay reached, next to what was recorded."""

    inputs: int
    tick: int
    digest: str
    expected: str
    """Empty if the recording stops early, as it does when a server crashes."""
    differs: tuple[str, ...] = ()
    """The ids of what came out differently."""

    @property
    def identical(self) -> bool:
        return self.digest == self.expected


def _records(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        for line in file:
            if line.endswith("\n"):  # The last line of a crashed recording may be cut short.
                yield json.loads(line)


def replay(
    path: Path, game: Game | None = None, find: Callable[[str], Game] = load_game
) -> Outcome:
    """Play a recording again. ``find`` opens the game it names, unless ``game`` is given."""
    records = _records(path)
    first = next(records, None)
    if first is None or "snapshot" not in first:
        raise ValueError(f"{path} is not a recording made with --record")
    game = game or find(first["game"])
    content, _ = ContentSet(game.types, game.rules).patched(Change(*c) for c in first["content"])
    simulation = Simulation.restore(game, content, first["snapshot"])
    inputs, expected, parts = 0, "", {}
    for record in records:
        if "digest" in record:
            expected, parts = record["digest"], record.get("parts", {})
            break
        simulation.apply(INPUTS.validate_python(record))
        inputs += 1
    world = simulation.world
    differs: tuple[str, ...] = ()
    digest = world.digest()
    if expected and digest != expected:
        found = world.digests()
        ids = sorted(found.keys() | parts.keys())
        differs = tuple(id for id in ids if found.get(id) != parts.get(id))
    return Outcome(inputs, world.tick, digest, expected, differs)
