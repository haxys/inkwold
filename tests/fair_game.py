"""A small game in which players band together, write, trade and rent, tried out at a fair."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from engine.api import Component, Entity, Game, GroupKind, Money, Settings
from engine.content.contentset import ContentSet
from engine.content.files import load
from engine.inputs import Input, Join, Say, Tick
from engine.simulation import Simulation
from tests.support import Typist


@dataclass(slots=True)
class Pocket(Component):
    """What someone has to spend."""

    tokens: int = 0


def _give(who: Entity, amount: int) -> None:
    who.need(Pocket).tokens += amount


def tokens(who: Typist) -> int:
    return who.entity.need(Pocket).tokens


def build() -> Game:
    game = Game("fair", "Fair", Path(__file__).parent / "fair", Settings("fair.field"))
    game.add_component("pocket", Pocket)
    game.use_money(
        Money(
            has=lambda who: who.need(Pocket).tokens,
            give=_give,
            say=lambda amount: f"{amount} token{'s' * (amount != 1)}",
            units=("token", "tokens"),
        )
    )
    game.on_newcomer(lambda world, who: _give(who, 50))
    game.allow_mail(at="post")
    game.allow_groups(
        GroupKind("crew", most=3, short="c"),
        GroupKind("club", most=10, lasting=True, bank=8, bank_at="post", projects=True),
    )
    game.allow_trades()
    game.allow_property()
    game.allow_factions()
    game.allow_errands()
    return game


@lru_cache
def fair() -> tuple[Game, ContentSet]:
    game = build()
    content, problems = load(game.roots, game.types, game.rules)
    assert not [*problems, *game.faults(content)]
    return game, content


def gather(*names: str) -> list[Typist]:
    """These players, all standing in the field."""
    return at_once(Simulation(*fair(), seed=1), *names)


def at_once(simulation: Simulation, *names: str) -> list[Typist]:
    """Players who hear what comes of each other's typing, as they do on a server."""
    friends: list[Friend] = []
    for name in names:
        friends.append(Friend(simulation, name, others=friends))
        friends[-1].apply(Join(name=name))
    return list(friends)


@dataclass
class Friend(Typist):
    """One of several players in the same world."""

    others: list[Friend] = field(default_factory=list, repr=False)

    def apply(self, item: Input) -> str:
        start, deliveries = len(self.lines), self.simulation.apply(item)
        for friend in self.others:
            friend.hear(deliveries)
        return "\n".join(line.plain for line in self.lines[start:])

    def type(self, *commands: str) -> str:
        return "\n".join(self.apply(Say(player=self.id, text=command)) for command in commands)

    def wait(self, ticks: int) -> str:
        return "\n".join(filter(None, (self.apply(Tick()) for _ in range(ticks))))


def news(typist: Typist) -> str:
    """What someone has read since they were last asked."""
    words = "\n".join(line.plain for line in typist.lines)
    typist.lines.clear()
    return words
