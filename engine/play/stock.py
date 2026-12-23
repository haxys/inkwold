"""What rooms keep a supply of, and the creatures that live in them."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from engine.content.contentset import ContentSet
from engine.content.definitions import Item, Npc, Room
from engine.world.components import Haunt, Settled, Stocked
from engine.world.events import Taken
from engine.world.names import room_id
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


ENOUGH = -1
"""In place of a tick, while a room has as many creatures as it keeps."""


def restock(world: World) -> None:
    """Refill rooms that keep a supply of something."""
    for ref, room in world.content.all(Room).items():
        if not room.stock:
            continue
        place = world.entities[room_id(ref)]
        stocked = place.need(Stocked)
        for entry in room.stock:
            last = stocked.filled.get(entry.item)
            if last is not None and (not entry.every or world.minutes_since(last) < entry.every):
                continue
            stocked.filled[entry.item] = world.tick
            if world.content.find(Item, entry.item) is None:
                continue
            present = sum(1 for i in world.items(place.id) if i.proto == entry.item)
            for _ in range(entry.count - present):
                world.spawn(entry.item, place.id)


def replace_taken(world: World, event: Taken) -> None:
    """Put back at once what a room always has, so that nobody leaves others without."""
    room, item = world.get(event.source), world.get(event.item)
    definition = world.place(room) if room else None
    if room is None or item is None or definition is None:
        return
    entry = next((s for s in definition.stock if s.item == item.proto and s.always), None)
    if entry and sum(i.proto == entry.item for i in world.items(room.id)) < entry.count:
        world.spawn(entry.item, room.id)


def _homes(content: ContentSet) -> list[tuple[str, Room]]:
    return [(room_id(ref), room) for ref, room in content.all(Room).items() if room.residents]


def settle_in(world: World) -> None:
    """Bring creatures into the rooms that keep them, and others in time for any that are gone."""
    homes: list[tuple[str, Room]] = world.content.cached("residents", _homes)
    if not homes:
        return
    living: Counter[tuple[str, str | None]] = Counter(
        (haunt.room, npc.proto) for npc in world.of_kind("npc") if (haunt := npc.get(Haunt))
    )
    for place, room in homes:
        short = world.entities[place].need(Settled).short
        for resident in room.residents:
            person = world.content.find(Npc, resident.npc)
            missing = resident.count - living[place, resident.npc]
            if person is None or not person.many or missing <= 0:
                short[resident.npc] = ENOUGH
                continue
            if short.get(resident.npc, ENOUGH) == ENOUGH and resident.npc in short:
                short[resident.npc] = world.tick
            since = short.get(resident.npc)
            if since is None or world.minutes_since(since) >= resident.every:
                short[resident.npc] = ENOUGH
                for _ in range(missing):
                    world.spawn_npc(resident.npc, place)


def install(game: Game) -> None:
    game.add_system("stock", restock, every=5)
    game.add_system("residents", settle_in, every=5)
    game.on(Taken, replace_taken)
    game.on_content(restock)
