"""What a place keeps of what happens in it."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.api import Claim, Component, Entity, Event, Given, Said, Used, World
from games.long_ebb.deeds import Deed, witness

KEEP = 60


@dataclass(slots=True)
class Trace:
    """One line of what happened, in neutral words, with the claim it proves if any."""

    tick: int
    words: str
    claim: Claim | None = None


@dataclass(slots=True)
class Salt(Component):
    traces: list[Trace] = field(default_factory=list)


def salted(world: World, room: Entity) -> bool:
    definition = world.place(room)
    return definition is not None and "unsalted" not in definition.tags


def soak(world: World, event: Event) -> None:
    """Record what happens, as an impartial onlooker would put it."""
    if not isinstance(event, (Said, Given, Used, Deed)) or not event.place or event.to:
        return
    room = world.get(event.place)
    if room is None or room.kind != "room" or not salted(world, room):
        return
    claim = witness(world, event) if isinstance(event, (Deed, Given)) else None
    if words := _put(world, event):
        traces = room.need(Salt).traces
        traces.append(Trace(world.tick, words, claim))
        if len(traces) > KEEP:
            del traces[next((i for i, trace in enumerate(traces) if trace.claim is None), 0)]


def _put(world: World, event: Event) -> str:
    """What happened in words that are nobody's in particular: the room itself looks on."""
    line = next((line for _, line in world.game.narrate(world, event, [world.state])), None)
    if isinstance(event, Used):
        return f"{world.name(event.actor or '')} uses {_the(world, event.target)}: {event.verb}."
    return line.plain if line else ""


def _the(world: World, id: str) -> str:
    entity = world.get(id)
    if entity is None:
        return "something"
    name = world.name(entity)
    return f"the {name}" if entity.kind == "item" else name
