"""Goods on their way from one shop to another, in someone's arms."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.api import Component, World, room_id
from games.long_ebb.trade.definitions import Haul, Shop
from games.long_ebb.trade.stock import put, shelf


@dataclass(slots=True)
class Load(Component):
    """Goods an NPC is carrying for a haul."""

    goods: dict[str, int] = field(default_factory=dict)


def haul(world: World) -> None:
    for ref, job in world.content.all(Haul).items():
        carrier = world.npc(job.carrier)
        source = world.content.find(Shop, job.source)
        target = world.content.find(Shop, job.to)
        if carrier is None or source is None or target is None:
            continue
        load = carrier.need(Load).goods
        if carrier.place == room_id(source.room) and not load.get(ref):
            wanted = _room_on(world, job.to, target, job.item)
            taken = min(job.load, shelf(world, job.source).get(job.item, 0), wanted)
            if taken > 0:
                put(world, job.source, job.item, -taken)
                load[ref] = taken
        elif carrier.place == room_id(target.room) and load.get(ref):
            put(world, job.to, job.item, load.pop(ref))


def _room_on(world: World, ref: str, shop: Shop, item: str) -> int:
    """How many more a shop would take before it had twice what it usually keeps."""
    ware = shop.wares.get(item)
    return 2 * ware.usual - shelf(world, ref).get(item, 0) if ware else 0
