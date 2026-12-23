"""What has come in tonight, by telephone and teletype, and who is there to hear it."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import Field

from engine.api import (
    Announced,
    ClockTime,
    Component,
    Conditions,
    Definition,
    Effects,
    Entity,
    NpcRef,
    World,
    npc_id,
)
from games.dead_air.board.desk import STUDIO
from games.dead_air.shift import Shift
from games.dead_air.signal import Signal

EXCHANGE = "town.exchange"
"""Where callers wait when they are not on the line."""


class Caller(Definition):
    """Somebody who telephones during the night."""

    npc: NpcRef
    """Who is ringing."""
    at: ClockTime
    """When the light comes on, as HH:MM."""
    patience: int = Field(default=20, ge=1, description="Minutes it rings, and minutes they hold.")
    until: Conditions = ()
    """They do not ring, or they ring off, once these hold for anyone on the crew."""
    ringing: str = Field(default="A line lights up.", description="Said in the studio.")
    wants: str = Field(default="", description="The mood of record that would please them.")
    pleased: Effects = ()
    """What happens if they hear what they asked for."""
    missed: Effects = ()
    """What happens if nobody picks up, or they hang up unhappy."""


@dataclass(slots=True)
class Lines(Component):
    ringing: str = ""
    since: int = 0
    holding: str = ""
    asked: str = ""
    """The caller waiting to hear a record."""
    asked_since: int = 0
    strips: list[str] = field(default_factory=list)
    whispered: int = 0
    night: int = 0


def tonight(world: World) -> Lines:
    """The state of the telephone and teletype, wiped when a new night has begun."""
    lines, shift = world.part(Lines), world.part(Shift)
    if lines.night != shift.number:
        send_home(world, lines.holding)
        lines = Lines(night=shift.number, whispered=world.tick)
        world.state.put(lines)
    return lines


def tell_studio(world: World, words: str, tone: str = "notice") -> None:
    studio = world.room(STUDIO)
    if studio:
        world.emit(Announced(words=words, tone=tone, place=studio.id))


def send_home(world: World, ref: str) -> None:
    caller = world.content.find(Caller, ref)
    npc = world.get(npc_id(caller.npc)) if caller else None
    signal, exchange = world.part(Signal), world.room(EXCHANGE)
    if npc and exchange:
        world.move(npc, exchange.id)
        if signal.patched == npc.id:
            signal.patched = ""
            signal.quiet_since = world.tick


def crew(world: World) -> list[Entity]:
    return [p for p in world.players() if p.id in world.part(Shift).crew]
