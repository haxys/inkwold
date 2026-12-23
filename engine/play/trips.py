"""Walking somewhere more than one room away, a step at a time."""

from __future__ import annotations

from engine.play.movement import exit_ahead, step
from engine.play.prose import remarks
from engine.play.routes import next_way
from engine.world.components import Conversation, Trip
from engine.world.entity import Entity
from engine.world.events import Halted, Said
from engine.world.world import World

STEP_TICKS = 1
PATIENCE = 60
"""How many ticks an NPC waits for the next thing somebody says to them, before moving on."""
LONGEST = 180
"""How many ticks an NPC will put off going altogether, however much is said."""
PARTINGS = (
    "Well, I'd better be off.",
    "I have to be getting on. Another time.",
    "You'll have to excuse me. I'm expected.",
)


def set_out(world: World, walker: Entity, goal: str, doing: str) -> None:
    """Send someone walking to a room. They take a step every few ticks."""
    trip = walker.need(Trip)
    trip.goal, trip.next_step, trip.doing = goal, world.tick + STEP_TICKS, doing
    trip.held = 0


def stride(world: World, walker: Entity, way: str) -> str | None:
    """A step taken without looking, which a player would want to be asked about if unwise."""
    ahead = exit_ahead(world, walker, way)
    if walker.kind == "player" and ahead:
        worries = " ".join(remarks(world, world.game.cautions, walker, ahead.room, way))
        if worries:
            return f"{worries} Type “{way}” if you mean to go on."
    return step(world, walker, way)


def walk(world: World) -> None:
    """Advance everyone who is on their way somewhere by one room."""
    setting_off = [
        (walker, trip)
        for walker in [*world.of_kind("npc"), *world.players()]
        if (trip := walker.get(Trip)) and trip.goal and trip.next_step <= world.tick
    ]
    for walker, trip in setting_off:
        trip.next_step = world.tick + STEP_TICKS
        _go_on(world, walker, trip)


def _go_on(world: World, walker: Entity, trip: Trip) -> None:
    if walker.place == trip.goal:
        trip.goal = ""
        return
    way = next_way(world, walker.place or "", trip.goal, walker)
    if way and walker.kind == "npc" and _is_kept(world, walker, trip):
        return
    reason = stride(world, walker, way) if way else "You can't find a way there."
    if reason or walker.place == trip.goal:
        trip.goal = ""
    if reason and walker.kind == "player":
        world.tell(walker, f"You stop. {reason}", "quiet")
        world.emit(Halted(actor=walker.id, to=(walker.id,), place=walker.place))


def _is_kept(world: World, npc: Entity, trip: Trip) -> bool:
    """Whether an NPC stays a little longer for somebody. If they won't, they say goodbye."""
    talks = [
        (player, talk)
        for player in world.around(npc)
        if player.kind == "player"
        and (talk := player.get(Conversation))
        and talk.partner == npc.id
        and talk.node
    ]
    if trip.held < LONGEST and any(world.tick - talk.since < PATIENCE for _, talk in talks):
        trip.held += STEP_TICKS
        return True
    person = world.person(npc)
    for player, talk in talks:
        words = world.rng.choice((person.parting if person else ()) or PARTINGS)
        world.emit(Said(actor=npc.id, place=npc.place, listener=player.id, words=words))
        talk.node = ""
    return False
