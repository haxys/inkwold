"""What a clause does once it is in force."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Literal

from engine.api import Entity, Event, Guard, Moved, World, passes
from games.long_ebb.compact.clauses import Breach, Clause, Compact, in_force
from games.long_ebb.deeds import do

BREACH_EVERY = 120


def bar(action: Literal["move", "take", "give"]) -> Guard:
    def guard(world: World, actor: Entity, thing: Entity | None, way: str) -> str | None:
        for _, clause, _law in in_force(world):
            for bar in clause.bars:
                if bar.action == action and passes(bar.when, world.context(actor, thing)):
                    return bar.say
        return None

    return guard


def think_twice(world: World, walker: Entity, destination: Entity, way: str) -> str | None:
    """Warn someone walking by name before a step that the compact forbids."""
    ahead = Moved(actor=walker.id, place=destination.id, origin=walker.place, way=way)
    broken = next(_broken(world, walker, ahead), None)
    return f"Going on would break the compact: “{broken[1].title}”." if broken else None


def _broken(world: World, actor: Entity, event: Event) -> Iterator[tuple[str, Clause, Breach]]:
    """Everything in force that someone breaks by doing this."""
    for ref, clause, _ in list(in_force(world)):
        for breach in clause.breaches:
            if breach.on == event.kind and passes(breach.when, world.context(actor, actor, event)):
                yield ref, clause, breach


def watch(world: World, event: Event) -> None:
    """Turn a forbidden act into a deed that those present will talk about."""
    actor = world.get(event.actor)
    if actor is None or not event.place or not _answerable(world, actor):
        return
    breaches = world.part(Compact).breaches
    for ref, clause, breach in _broken(world, actor, event):
        key = f"{actor.id}|{ref}"
        if key in breaches and world.minutes_since(breaches[key]) < BREACH_EVERY:
            continue
        breaches[key] = world.tick
        world.tell(actor, f"That breaks the compact: “{clause.title}”.", "warning")
        do(world, actor, breach.deed, clause.title)


def _answerable(world: World, actor: Entity) -> bool:
    """Townsfolk keep to what they voted for, unless it is in their nature not to."""
    person = world.person(actor)
    return actor.kind == "player" or (person is not None and "scofflaw" in person.traits)
