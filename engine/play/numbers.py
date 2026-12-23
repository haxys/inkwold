"""Numbers that belong to a character, and gauges that empty and refill.

A *number* is worked out when somebody asks for it, from what a character wears, what they have
been lent for a while, and whatever a game adds. Nothing is stored but the loans, so there is no
total to fall out of step. A *gauge* is a number with a level: it can be spent, and comes back.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from engine.text import near_miss
from engine.world.components import Levels, Loan, Loans, Unique
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

type Amount = float | Callable[[World, Entity], float]
"""A fixed amount, or ``(world, who) -> amount`` when it depends on who it is about."""


@dataclass(frozen=True, slots=True)
class Gauge:
    """Something characters have only so much of, such as breath."""

    name: str
    label: str
    """What players see it called."""
    most: Amount
    """How much there is when it is full. Someone for whom this is 0 has none to lose."""
    recovers: Amount = 0
    """How much comes back with each tick."""


def _amount(world: World, who: Entity, amount: Amount) -> float:
    return amount(world, who) if callable(amount) else amount


def number(world: World, who: Entity, name: str, base: float = 0) -> float:
    """A number as it stands for someone: ``base``, and everything that adds to it."""
    total = base
    for item in {e.id: e for e in world.worn(who).values()}.values():
        total += lent_by(world, item).get(name, 0)
    loans = who.get(Loans)
    best: dict[str, float] = {}
    for loan in loans.lent if loans else ():
        if loan.number == name and loan.until > world.tick:
            best[loan.kind] = max(best.get(loan.kind, loan.by), loan.by)
    return total + sum(best.values()) + sum(add(world, who, name) for add in world.game.lenders)


def lent_by(world: World, item: Entity) -> dict[str, float]:
    """Everything an item adds to its wearer's numbers: its kind's share, and its own."""
    definition, own = world.item(item), item.get(Unique)
    lends = dict(definition.lends) if definition else {}
    for name, by in own.lends.items() if own else ():
        lends[name] = lends.get(name, 0) + by
    return lends


def worth_of(world: World, item: Entity) -> int:
    """What an item is worth, counting what sets it apart."""
    definition, own = world.item(item), item.get(Unique)
    return (definition.worth if definition else 0) + (own.worth if own else 0)


def lend(world: World, who: Entity, name: str, by: float, minutes: int, kind: str = "") -> None:
    """Add to someone's number for a while.

    Of several loans of one ``kind`` to the same number only the best counts, so two bowls of
    soup are no better than one.
    """
    loans = who.need(Loans)
    loans.lent = [loan for loan in loans.lent if loan.until > world.tick]
    loans.lent.append(Loan(name, by, world.tick + world.ticks(minutes), kind))


def _gauge(world: World, name: str) -> Gauge:
    gauges = world.game.gauges
    if name not in gauges:
        raise ValueError(f"there is no gauge called {name!r}{near_miss(name, gauges)}")
    return gauges[name]


def most(world: World, who: Entity, gauge: str) -> float:
    """How much of a gauge someone has when it is full."""
    return max(0.0, _amount(world, who, _gauge(world, gauge).most))


def level(world: World, who: Entity, gauge: str) -> float:
    """How much of a gauge someone has now."""
    full, levels = most(world, who, gauge), who.get(Levels)
    return min(full, levels.now.get(gauge, full)) if levels else full


def shift(world: World, who: Entity, gauge: str, by: float) -> float:
    """Fill a gauge, or empty it with a negative amount. Returns the new level."""
    full = most(world, who, gauge)
    now = round(max(0.0, min(full, level(world, who, gauge) + by)), 3)
    levels = who.need(Levels).now
    if now >= full:
        levels.pop(gauge, None)  # What is full says nothing, and stays full if it grows.
    else:
        levels[gauge] = now
    return now


def recover(world: World) -> None:
    """Give everyone awake back a little of what they have spent."""
    if not world.game.gauges:
        return
    for who in [*world.players(), *world.of_kind("npc")]:
        levels = who.get(Levels)
        for name in list(levels.now) if levels else ():
            gauge = world.game.gauges.get(name)
            back = _amount(world, who, gauge.recovers) if gauge else 0
            if back:
                shift(world, who, name, back)


def install(game: Game) -> None:
    game.add_system("recovery", recover)
