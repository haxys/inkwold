"""What rooms keep a supply of, and the creatures that live in them."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from engine.content.contentset import ContentSet
from engine.content.definitions import Item, Npc, Room, Stock
from engine.play.carrying import carried, stands_apart
from engine.play.prose import tell_of
from engine.world.components import Haunt, Issued, Settled, Stocked
from engine.world.entity import Entity
from engine.world.events import Dropped, Taken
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
        if any(entry.one_each for entry in room.stock):
            _clear_spares(world, place)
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


# --- One for each person ----------------------------------------------------------------------


def _given_out(world: World, item: Entity) -> Stock | None:
    """The stock that something lying in a room is part of, if it is one for each person.

    Whatever somebody has altered is theirs, and no longer part of it.
    """
    room = world.get(item.place)
    definition = world.place(room) if room else None
    if definition is None or stands_apart(world, item) or item.name:
        return None
    return next((s for s in definition.stock if s.item == item.proto and s.one_each), None)


def one_each(world: World, actor: Entity, item: Entity | None, way: str) -> str | None:
    """A guard: whoever has one of these leaves the rest for others."""
    if item is None or not _given_out(world, item) or not carried(world, actor, item.proto or ""):
        return None
    return f"You have {world.label(item)} already. This is for whoever comes next."


def _clear_spares(world: World, room: Entity) -> None:
    """Clear away more than a room gives out, such as what people have put back."""
    seen: Counter[str] = Counter()
    for item in world.items(room.id):
        if stock := _given_out(world, item):
            seen[stock.item] += 1
            if seen[stock.item] > stock.count:
                world.destroy(item)


def put_back(world: World, event: Dropped) -> None:
    """Clear away what was put down where it came from, once for everything put down together."""
    room, item, actor = world.get(event.place), world.get(event.item), world.get(event.actor)
    if room is None or item is None or item.place != room.id:
        return
    stock = _given_out(world, item)
    if stock is None:
        return
    before = len(world.items(room.id))
    _clear_spares(world, room)
    if (
        actor
        and len(world.items(room.id)) < before
        and (words := tell_of(world, actor, stock.put_back))
    ):
        world.tell(actor, words, "quiet")


def note_issued(world: World, event: Taken) -> None:
    """Remember who took what, and bring back the last one if they left it lying about."""
    room, item, actor = world.get(event.source), world.get(event.item), world.get(event.actor)
    definition = world.place(room) if room else None
    if definition is None or item is None or actor is None or stands_apart(world, item):
        return
    if not any(s.item == item.proto and s.one_each for s in definition.stock):
        return
    issued, kind = actor.need(Issued).items, item.proto or ""
    last = world.get(issued.get(kind))
    issued[kind] = item.id
    if last and last is not item and not stands_apart(world, last) and _left_lying(world, last):
        world.destroy(last)
        world.tell(actor, "The last one you had has been brought back.", "quiet")


def _left_lying(world: World, item: Entity) -> bool:
    """Whether something is in a room, or in a container there, and nobody has it."""
    holder = world.get(item.place)
    while holder and holder.kind == "item":
        holder = world.get(holder.place)
    return holder is not None and holder.kind == "room"


# --- Creatures --------------------------------------------------------------------------------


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
    game.add_guard("take", one_each)
    game.on(Taken, note_issued)
    game.on(Taken, replace_taken)
    game.on(Dropped, put_back)
    game.on_content(restock)
