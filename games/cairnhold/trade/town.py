"""What the day does to every shop."""

from __future__ import annotations

from engine.api import Entity, Hour, World, worth_of
from games.cairnhold.trade.consigning import settle
from games.cairnhold.trade.definitions import Market, OnSale, Shop
from games.cairnhold.trade.stalls import Stall, every_stall
from games.cairnhold.trade.stands import Stand, every_stand

RESTOCK_AT = (5, 11, 17, 23)
"""The hours when a cart comes up the road."""
BUYERS = (
    "A carter from the south",
    "One of the gate guard",
    "A drover",
    "Somebody's aunt",
    "A traveller who did not give a name",
    "A miner with a week's pay",
)


def hourly(world: World, event: Hour) -> None:
    """Restock when a cart comes in, and let the townspeople buy through the day."""
    if event.hour in RESTOCK_AT:
        restock(world)
    if 8 <= event.hour <= 20:
        for stall in every_stall(world):
            for item in stall.shelf:
                _tempt(stall, item)
        for stand in every_stand(world):
            _stop_at(stand)


def _tempt(stall: Stall, item: Entity) -> None:
    """Perhaps have somebody from the town buy what a player has left to be sold."""
    world, sale = stall.world, item.need(OnSale)
    owner = world.get(sale.owner) if sale.owner else None
    ratio = sale.price / max(1, worth_of(world, item))
    if owner and world.rng.randrange(100) < _appetite(ratio):
        settle(stall, owner, world.name(item), sale.price, world.rng.choice(BUYERS))
        world.destroy(item)


def _stop_at(stand: Stand) -> None:
    """Perhaps have one person who is passing buy one thing from a player's stall."""
    world, goods = stand.world, stand.goods
    if not goods:
        return
    item = world.rng.choice(goods)
    if world.rng.randrange(100) < _appetite(stand.prices[item.id] / max(1, worth_of(world, item))):
        stand.sell(item, world.rng.choice(BUYERS))
        world.destroy(item)


def _appetite(ratio: float) -> int:
    """The chance in 100, each hour of the day, that somebody pays this much for each worth."""
    if ratio <= 1:
        return 70
    return 40 if ratio <= 1.25 else 18 if ratio <= 1.5 else 0


def restock(world: World) -> None:
    """A cart is in: goods come up the road, and every shop has silver again."""
    for stall in every_stall(world):
        shop, stock = stall.shop, stall.stock
        stall.take(max(shop.silver, stall.silver // 2) - stall.silver)
        for item, count in list(stock.items()):  # What people sold goes south, a half at a time.
            stock[item] = max(shop.sells.get(item, 0), count // 2)
        for old in stall.bought[: (len(stall.bought) + 1) // 2]:
            world.destroy(old)
        for item, count in shop.sells.items():
            stock[item] = max(count, stock.get(item, 0))


def open_new(world: World) -> None:
    """Give a shop that has only just been written its first goods."""
    market = world.part(Market)
    for ref, shop in world.content.all(Shop).items():
        if ref not in market.silver:
            market.silver[ref] = shop.silver
            market.stock[ref] = dict(shop.sells)
