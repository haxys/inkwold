"""One step, and everything that comes of being somewhere else."""

from __future__ import annotations

from dataclasses import dataclass

from engine.content.definitions import OPPOSITE, Exit
from engine.content.rules import passes
from engine.world.components import Attention, Conversation, Explored
from engine.world.entity import Entity
from engine.world.events import Announced, Departed, Moved
from engine.world.world import World


@dataclass(frozen=True, slots=True)
class Ahead:
    """An exit from where someone is, and the room beyond it."""

    exit: Exit
    room: Entity


def exit_ahead(world: World, mover: Entity, way: str) -> Ahead | None:
    """What lies through an exit, if there is such an exit where they are."""
    place = world.where(mover)
    room = world.place(place) if place else None
    exit = room.exits.get(way) if room else None
    beyond = world.room(exit.to) if exit else None
    return Ahead(exit, beyond) if exit and beyond else None


def step(world: World, mover: Entity, way: str) -> str | None:
    """Move through an exit. Returns why not, if it cannot be done."""
    ahead = exit_ahead(world, mover, way)
    if ahead is None:
        return "There's no way through there."
    if ahead.exit.when and not passes(ahead.exit.when, world.context(mover, world.here(mover))):
        return ahead.exit.blocked or "The way is blocked."
    reason = world.game.refusal("move", world, mover, ahead.room, way)
    if reason:
        return reason
    relocate(world, mover, ahead.room, way)
    return None


def closed(world: World, mover: Entity, way: str) -> str:
    """Why the game's rules would turn someone back from an exit now, or an empty string.

    An exit's own conditions are left for the player to find out by trying.
    """
    ahead = exit_ahead(world, mover, way)
    if ahead is None:
        return ""
    return world.game.refusal("move", world, mover, ahead.room, way) or ""


def relocate(world: World, mover: Entity, destination: Entity, way: str = "") -> None:
    """Put a character in a room and let both rooms know."""
    origin = world.where(mover)
    if origin is destination:
        return
    origin_id = origin.id if origin else None
    back = _way_back(world, origin, destination, way) if origin and way else ""
    if origin:
        world.emit(Departed(actor=mover.id, place=origin.id, way=way, destination=destination.id))
    world.move(mover, destination.id)
    if mover.kind == "player":
        explored = mover.need(Explored)
        explored.rooms.setdefault(destination.id, world.tick)
        explored.came_from = origin_id or ""
        end_talk(mover)
    world.emit(Moved(actor=mover.id, place=destination.id, origin=origin_id, way=way, back=back))


def _way_back(world: World, origin: Entity, destination: Entity, way: str) -> str:
    """The exit in ``destination`` that leads back, as arrivals are described."""
    room = world.place(destination)
    exits = room.exits.items() if room else ()
    return next((name for name, exit in exits if exit.to == origin.proto), OPPOSITE.get(way, ""))


def evict(world: World, place: Entity, refuge: Entity, words: str) -> None:
    """Move every character out of a room at once, telling them why."""
    for occupant in world.characters(place.id):
        if occupant.kind == "player":
            world.emit(Announced(to=(occupant.id,), words=words, tone="warning"))
        relocate(world, occupant, refuge)


def end_talk(player: Entity) -> None:
    """Leave a conversation, and any question that was open in it."""
    player.drop(Conversation)
    attention = player.get(Attention)
    if attention:
        attention.question, attention.choices = "", []
