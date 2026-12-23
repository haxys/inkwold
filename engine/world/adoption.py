"""Bringing a live world into line with content that has changed."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.content.definitions import Item, Npc, Room
from engine.world.components import Haunt
from engine.world.entity import Entity
from engine.world.names import npc_id, room_id
from engine.world.population import Population

if TYPE_CHECKING:
    from engine.world.world import World


def reconcile(world: World, population: Population) -> None:
    """Make live instances match the world's content.

    * New rooms and NPCs appear. NPCs start at home with what they carry.
    * Changed definitions apply to existing instances at once; positions, flags, needs,
      memories and belongings are kept.
    * Deleted NPCs and items vanish. Anyone in a deleted room is moved to the start room,
      which itself always stays.
    """
    start = room_id(world.game.settings.start_room)
    _bring_in(world, population, start)
    for entity in population.entities.copy().values():
        if entity.id != start and not _belongs(world, entity):
            if entity.kind == "room":
                _clear(world, entity, start)
            world.destroy(entity)


def _bring_in(world: World, population: Population, start: str) -> None:
    """Add the rooms and people that there should be one of, and isn't."""
    for ref in world.content.all(Room):
        if room_id(ref) not in population.entities:
            population.add(Entity(room_id(ref), "room", ref))
    for ref, npc in world.content.all(Npc).items():
        if not npc.many and npc_id(ref) not in population.entities:
            home = room_id(npc.home) if room_id(npc.home) in population.entities else start
            equip(world, population.add(Entity(npc_id(ref), "npc", ref, home)), npc)


def equip(world: World, npc: Entity, definition: Npc) -> None:
    """Give someone new whatever they are said to carry."""
    for item in definition.carries:
        if world.content.find(Item, item):
            world.spawn(item, npc.id)


def _belongs(world: World, entity: Entity) -> bool:
    """Whether what an entity was made from is still there, and still the same sort of thing."""
    if entity.proto is None:
        return True
    person = world.person(entity)
    if person and person.many != entity.has(Haunt):
        return False
    return world.definition(entity) is not None


def _clear(world: World, room: Entity, refuge: str) -> None:
    for occupant in world.inside(room.id):
        if occupant.kind != "item":
            world.move(occupant, refuge)
            world.tell(occupant, "The place you were in is no longer there.", "warning")
