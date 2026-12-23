"""What things cost, which follows what is left of them."""

from __future__ import annotations

import math

from engine.api import Entity, World, regard
from games.long_ebb import senses
from games.long_ebb.compact.clauses import measure
from games.long_ebb.trade.definitions import Shop
from games.long_ebb.trade.stock import shelf

SELL_SHARE = 0.6


def scarcity(usual: int, stock: int) -> float:
    """1 at the usual level, up to 2 on an empty shelf, down to a half in a glut."""
    return max(0.5, min(2.0, 2 * usual / (usual + max(0, stock))))


def price(world: World, shop: str, item: str, buyer: Entity | None = None) -> int:
    """What a buyer pays for one, including any levy."""
    cost = asking(world, shop, item, buyer)
    return cost + levy(world, cost)


def asking(world: World, shop: str, item: str, buyer: Entity | None) -> int:
    """What the shop itself wants, after scarcity, standing and any agreed cap."""
    definition = world.content.need(Shop, shop)
    ware = definition.wares[item]
    cost = ware.price * scarcity(ware.usual, shelf(world, shop).get(item, 0))
    keeper = world.npc(definition.keeper) if definition.keeper else None
    if keeper and buyer:
        cost *= 1 - regard(world, keeper, buyer) / 400
    cap = measure(world, "cap")
    if cap is not None:
        cost = min(cost, ware.price * cap / 100)
    return max(1, round(cost))


def levy(world: World, cost: int) -> int:
    return math.ceil(cost * (measure(world, "levy") or 0) / 100)


def offer(world: World, shop: str, item: str) -> int:
    """What the shop pays for one."""
    ware = world.content.need(Shop, shop).wares[item]
    stock = shelf(world, shop).get(item, 0)
    return max(1, int(ware.price * scarcity(ware.usual, stock) * SELL_SHARE))


def appraise(world: World, viewer: Entity, target: Entity) -> str:
    """A practised hand knows what a thing would fetch, and where."""
    if viewer.kind != "player" or target.kind != "item" or not senses.has(viewer, "hand"):
        return ""
    best = max(
        (
            (offer(world, ref, target.proto or ""), shop.room)
            for ref, shop in world.content.all(Shop).items()
            if target.proto in shop.wares
        ),
        default=None,
    )
    if best is None:
        return ""
    room = world.room(best[1])
    return f"Your hands say it would fetch {best[0]} at {world.name(room) if room else 'market'}."
