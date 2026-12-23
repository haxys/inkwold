"""Shared helpers: a tiny game, and a player that types and reads."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from engine.content.contentset import ContentSet
from engine.content.files import load
from engine.game import Game, Settings
from engine.inputs import Join, Say, Tick
from engine.simulation import Simulation
from engine.text import Line
from engine.world.entity import Entity
from engine.world.names import player_id
from engine.world.world import Delivery, World

BENCH = Path(__file__).parent / "bench"


def bench_game(content: Path = BENCH) -> Game:
    return Game("bench", "Bench", content, Settings(start_room="yard.gate"))


@lru_cache
def bench() -> tuple[Game, ContentSet]:
    game = bench_game()
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))
    return game, content


@dataclass
class Typist:
    """A player in a simulation, seen from outside."""

    simulation: Simulation
    name: str
    lines: list[Line] = field(default_factory=list)

    @property
    def id(self) -> str:
        return player_id(self.name)

    @property
    def entity(self) -> Entity:
        return self.simulation.world.entities[self.id]

    @property
    def place(self) -> str:
        return (self.entity.place or "").removeprefix("room/")

    def hear(self, deliveries: Iterable[Delivery]) -> None:
        self.lines += [d.line for d in deliveries if d.to == self.id]

    def type(self, *commands: str) -> str:
        """Type lines and return everything read in response."""
        start = len(self.lines)
        for command in commands:
            self.hear(self.simulation.apply(Say(player=self.id, text=command)))
        return "\n".join(line.plain for line in self.lines[start:])

    def wait(self, ticks: int) -> str:
        start = len(self.lines)
        for _ in range(ticks):
            self.hear(self.simulation.apply(Tick()))
        return "\n".join(line.plain for line in self.lines[start:])


def join(simulation: Simulation, name: str = "Ada", *grants: str) -> Typist:
    typist = Typist(simulation, name)
    typist.hear(simulation.apply(Join(name=name, grants=grants)))
    return typist


def start(seed: int = 1) -> Simulation:
    return Simulation(*bench(), seed=seed)


def bench_world(*names: str) -> tuple[World, list[Entity]]:
    """A world with these players standing at its gate."""
    simulation = start()
    typists = [join(simulation, name) for name in names]
    return simulation.world, [t.entity for t in typists]
