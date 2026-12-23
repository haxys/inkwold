"""Where someone's day has got to, and whether they are asleep in it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.content.definitions import Npc, RoutineStep, minutes
from engine.world.components import Drives, Task, Trip
from engine.world.names import room_id

if TYPE_CHECKING:
    from engine.world.entity import Entity
    from engine.world.world import World


def current_step(person: Npc, minute_of_day: int) -> RoutineStep | None:
    """The routine entry in force now. Before the first entry, yesterday's last applies."""
    if not person.routine:
        return None
    ordered = sorted(person.routine, key=lambda s: minutes(s.start))
    begun = [s for s in ordered if minutes(s.start) <= minute_of_day]
    return begun[-1] if begun else ordered[-1]


def asleep(world: World, npc: Entity) -> bool:
    """Whether an NPC is sleeping where they are, going by their routine."""
    person, trip = world.person(npc), npc.get(Trip)
    step = current_step(person, world.minute_of_day) if person else None
    return bool(step and step.asleep and npc.place == room_id(step.at) and not (trip and trip.goal))


def rouse(world: World, who: Entity, npc: Entity) -> None:
    """Let someone who is spoken to in their sleep be seen to wake."""
    if asleep(world, npc):
        world.tell(who, f"{world.name(npc)} opens one eye.", "quiet")


def presence(world: World, character: Entity) -> str:
    """How someone in the room is listed after their name: *is here, mending a net*."""
    person = world.person(character)
    if person is None:
        return "is here"
    activity = doing(world, character)
    return f"{person.presence}, {activity}" if activity else person.presence


def doing(world: World, npc: Entity) -> str:
    """What an NPC is visibly up to, completing *Mara is ...*."""
    person, task = world.person(npc), npc.get(Task)
    if person is None:
        return ""
    if task and task.doing:
        return task.doing
    trip, drives = npc.get(Trip), npc.get(Drives)
    if trip and trip.goal:
        return trip.doing or "on the way somewhere"
    if drives and drives.pursuing in person.needs:
        return person.needs[drives.pursuing].doing
    step = current_step(person, world.minute_of_day)
    return step.doing if step and npc.place == room_id(step.at) else ""
