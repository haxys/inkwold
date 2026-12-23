"""The shapes of what a game can plug in. Each is a plain function, or a name with a summary."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from engine.world.components import Claim
    from engine.world.entity import Entity
    from engine.world.events import Event
    from engine.world.world import World

type Handler = Callable[[World, Any], None]
"""``(world, event)``: reacts to an event."""
type System = Callable[[World], None]
"""``(world)``: runs as time passes."""
type Job = Callable[[World, dict[str, Any]], None]
"""``(world, data)``: does what was scheduled, with the data it was scheduled with."""
type Remark = Callable[[World, Entity], str]
"""``(world, reader)``: a sentence for them, or nothing."""
type Describer = Callable[[World, Entity, Entity], str]
"""``(world, viewer, target)``: a sentence about it for whoever is looking, or nothing."""
type Offers = Callable[[World, Entity, Entity], list[str]]
"""``(world, viewer, target)``: the names of commands that suit it, for buttons."""
type Lender = Callable[[World, Entity, str], float]
"""``(world, who, number)``: how much to add to that number of theirs."""
type Welcome = Callable[[World, Entity], None]
"""``(world, player)``: sets up someone who has just been created."""
type Farewell = Callable[[World, Entity], None]
"""``(world, player)``: settles what someone leaves behind, just before they are deleted."""
type Settler = Callable[[World], None]
"""``(world)``: puts things in order when the world starts or its content changes."""
type Guarded = Literal["move", "take", "drop", "give", "wear"]
"""What a guard can forbid."""
type Guard = Callable[[World, Entity, Entity | None, str], str | None]
"""``(world, actor, thing, way) -> reason`` it is not allowed, or None.

``thing`` is the room ahead for ``move`` and the item otherwise. ``way`` is the exit for
``move``, the id of whoever would receive the item for ``give``, and for ``drop`` the id of what
it would go in, or nothing if that is the room.
"""
type Caution = Callable[[World, Entity, Entity, str], str | None]
"""``(world, walker, destination, way) -> why`` a sensible person would stop and think first."""
type Witness = Callable[[World, Event], Claim | None]
"""``(world, event) -> claim``: what someone who saw it believes, or None to leave it to others."""
type Taker = Callable[[World, Entity, Entity, Entity], bool]
"""``(world, giver, receiver, item) -> dealt with``: what comes of giving an NPC something."""
type Answer = Callable[[World, Entity, Entity, str], bool]
"""``(world, player, npc, topic) -> answered``."""


@dataclass(frozen=True, slots=True)
class Money:
    """What people in a game pay each other with, for the parts of the engine that move it."""

    has: Callable[[Entity], int]
    """How much someone has."""
    give: Callable[[Entity, int], None]
    """Give someone an amount, or take it if it is negative."""
    say: Callable[[int], str]
    """An amount in words: *12 marks*."""
    units: tuple[str, ...] = ()
    """What players may call it after a number: *marks*, *mark*."""


@dataclass(frozen=True, slots=True)
class Mechanic:
    """A rule of play that must have a help topic. The test suite enforces it."""

    name: str
    summary: str
