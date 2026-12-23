"""Where someone stands in a fight, and where fights are allowed."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.api import Component, Entity, Event, World

CALM_AFTER = 15
"""Ticks after the last blow before someone counts as out of a fight."""
ARENA = "arena"
"""The tag of rooms where people may fight each other."""

ARMS, GUARD, SHADOW = "ways.arms", "ways.guard", "ways.shadow"
"""Skills that fighting teaches."""


@dataclass(slots=True)
class Fight(Component):
    """Where someone stands in a fight."""

    target: str = ""
    """Whom they are attacking."""
    guard: str = ""
    """'block' or 'dodge' while they are ready for a blow."""
    hot: int = -CALM_AFTER
    """The tick they last gave or took a blow."""
    open: int = 0
    """The tick until which they are off balance, and easier to hurt."""
    next: int = 0
    """The tick a creature may attack again."""
    rallied: bool = False
    """Whether their second wind has come in this fight."""
    calm: int = 0
    """The tick until which a creature has forgotten what it was angry about."""
    noticed: dict[str, int] = field(default_factory=dict)
    """Whom a creature has seen, and when."""
    move: str = ""
    """How a player means to swing next, in the ring."""
    longer: int = 0
    """Extra seconds of warning that a player has asked for."""


@dataclass(slots=True)
class Held(Component):
    """Something has hold of someone, who can neither fight nor walk."""

    by: str = ""
    until: int = 0
    """The tick it would let go of its own accord."""
    crush: int = 0
    """The harm it does each second until then."""


@dataclass(slots=True)
class Hurt(Component):
    """Who has harmed a creature, and how much."""

    by: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class Bested(Component):
    """How many of each kind of creature someone has helped to kill."""

    kinds: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fell(Event):
    """Someone was beaten. ``actor`` is who fell and ``by`` whoever struck last."""

    kind = "fell"
    memorable = True
    by: str = ""
    what: str = ""
    """The kind of creature it was, if it was one."""
    helped: tuple[str, ...] = ()
    """Everyone here who had a hand in it."""

    def subjects(self) -> tuple[str, ...]:
        return (self.actor,) if self.actor else ()


def holder_of(world: World, who: Entity) -> Entity | None:
    """What has hold of someone, if anything does."""
    held = who.get(Held)
    if held is None or held.until <= world.tick:
        return None
    by = world.get(held.by)
    return by if by and by.place == who.place else None


def fighting(world: World, who: Entity) -> bool:
    """Whether someone has given or taken a blow in the last few seconds."""
    fight = who.get(Fight)
    return fight is not None and world.tick - fight.hot < CALM_AFTER


def in_arena(world: World, who: Entity) -> bool:
    """Whether someone stands where people may fight each other."""
    room = world.where(who)
    place = world.place(room) if room else None
    return place is not None and ARENA in place.tags
