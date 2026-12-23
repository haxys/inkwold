"""What NPCs do when no one is watching: routines, needs, company and memory.

Every NPC thinks on its own staggered tick. An urgent need outranks the routine; otherwise
the clock decides where they should be. NPCs who find themselves together *meet*, which is
where games hook in gossip, trade or quarrels.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.content.definitions import Npc
from engine.content.rules import passes, run
from engine.play.routes import next_way
from engine.play.routines import asleep, current_step
from engine.play.trips import set_out
from engine.world.components import Drives, Haunt, Trip
from engine.world.entity import Entity
from engine.world.events import Emoted
from engine.world.names import room_id
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


THINK_EVERY = 5
"""How many ticks pass between one thought and the next."""
IDLE_PERCENT = 6
"""How often a thought with nothing better to do becomes a habit."""


def think(world: World) -> None:
    for index, npc in enumerate(list(world.of_kind("npc"))):
        if (world.tick + index) % THINK_EVERY == 0:
            person = world.person(npc)
            if person:
                _think(world, npc, person)


def _think(world: World, npc: Entity, person: Npc) -> None:
    _feel(world, npc, person)
    trip = npc.get(Trip)
    if trip and trip.goal:
        return
    if person.needs and _pursue(world, npc, person):
        return
    goal = _belongs(world, npc, person)
    if npc.place != goal and goal in world.entities and next_way(world, npc.place or "", goal, npc):
        set_out(world, npc, goal, "")
    else:
        _fidget(world, npc, person)


def _belongs(world: World, npc: Entity, person: Npc) -> str:
    """Where someone should be now: where their day has got to, or their home."""
    step, haunt = current_step(person, world.minute_of_day), npc.get(Haunt)
    if step:
        return room_id(step.at)
    return haunt.room if haunt else room_id(person.home)


def _fidget(world: World, npc: Entity, person: Npc) -> None:
    """Now and then, show one of someone's habits, and not the same one twice running."""
    habits = [h for h in person.idle if h.at is None or room_id(h.at) == npc.place]
    if not habits or not npc.place or asleep(world, npc):
        return
    if world.rng.randrange(100) < IDLE_PERCENT:
        drives = npc.need(Drives)
        habit = world.rng.choice([h for h in habits if h.does != drives.habit] or habits)
        drives.habit = habit.does
        world.emit(Emoted(actor=npc.id, place=npc.place, words=habit.does))


def _feel(world: World, npc: Entity, person: Npc) -> None:
    if not person.needs:
        return
    drives = npc.need(Drives)
    hours = THINK_EVERY / world.game.settings.ticks_per_minute / 60
    for name, need in person.needs.items():
        level = drives.levels.get(name)
        if level is None:
            level = float(world.rng.randrange(need.urgent))
        drives.levels[name] = round(min(100.0, level + need.per_hour * hours), 3)


def _pursue(world: World, npc: Entity, person: Npc) -> bool:
    """Act on the most pressing need. Returns whether it kept the NPC busy."""
    drives = npc.need(Drives)
    pressing = [
        (drives.levels.get(name, 0.0) - need.urgent, name)
        for name, need in person.needs.items()
        if drives.levels.get(name, 0.0) >= need.urgent
    ]
    if not pressing:
        drives.pursuing = ""
        return False
    name = max(pressing)[1]
    need = person.needs[name]
    goal = room_id(need.go) if need.go else npc.place
    if goal and npc.place != goal and goal in world.entities:
        drives.pursuing = name
        set_out(world, npc, goal, need.doing)
        return True
    context = world.context(npc, npc)
    if not passes(need.when, context):
        # Nothing to be had. Give up for now and let the lack keep growing.
        drives.pursuing = ""
        return False
    drives.levels[name] = max(0.0, drives.levels[name] - need.relief)
    drives.pursuing = ""
    run(need.do, context)
    return True


def install(game: Game) -> None:
    game.add_system("npcs", think)
