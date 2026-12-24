"""Buying and selling."""

from __future__ import annotations

from itertools import accumulate

from engine.api import (
    Entity,
    Item,
    Refused,
    Turn,
    Unique,
    World,
    capacity_of,
    command,
    load_of,
    number,
    so_many,
)
from games.cairnhold.purse import pay, silver_of
from games.cairnhold.trade.browsing import all_alike
from games.cairnhold.trade.consigning import settle
from games.cairnhold.trade.definitions import OnSale
from games.cairnhold.trade.prices import asking, check_takes, offers_for, price_of
from games.cairnhold.trade.stalls import Stall, need_stall
from games.cairnhold.trade.stands import buy_from_stand, is_row
from games.cairnhold.trade.telling import traded

SHELF = 12
"""How many one-off things a shop keeps."""


@command(
    "buy",
    "{number:number} {ware:ware}",
    "{ware:ware}",
    help="Buy something from whoever is selling here.",
    verbs=["purchase", "pay for"],
    group="Trading",
)
def buy(turn: Turn) -> None:
    what = turn.text("ware")
    if is_row(turn.world, turn.here):
        buy_from_stand(turn, what)
        return
    stall = need_stall(turn)
    if what.startswith("item/"):
        _buy_one(turn, stall, what)
    else:
        count = max(1, turn.number("number")) if turn.has("number") else 1
        _buy_some(turn, stall, what, count)


def _buy_some(turn: Turn, stall: Stall, ref: str, count: int) -> None:
    """Buy some of what the shop has plenty of."""
    world, player, kind = turn.world, turn.player, turn.world.content.need(Item, ref)
    there = stall.stock.get(ref, 0)
    if there <= 0:
        raise Refused(f"There is no {kind.name} left. There will be more when the next cart is in.")
    if there < count:
        raise Refused(f"Only {there} left. There will be more when the next cart is in.")
    price = asking(world, player, kind.worth) * count
    _check_can_buy(world, player, price, kind.bulk * count - kind.capacity)
    pay(player, -price)
    stall.take(price)
    stall.stock[ref] = there - count
    for _ in range(count):
        world.spawn(ref, player.id)
    traded(stall, player, "bought", _several(kind, count), ref, price)


def _several(kind: Item, count: int) -> str:
    return kind.name if count == 1 else f"{count} {kind.plural_name}"


def _check_can_buy(world: World, who: Entity, price: int, bulk: int) -> None:
    """Stop here, and say so, if someone can't pay for something or carry it off."""
    short = price - silver_of(who)
    if short > 0:
        raise Refused(f"That is {price} silver, and you are {short} short.")
    if load_of(world, who) + bulk > capacity_of(world, who):
        raise Refused("You couldn't carry it.")


def _buy_one(turn: Turn, stall: Stall, id: str) -> None:
    """Buy something there is only one of, or take back what is yours."""
    world, player = turn.world, turn.player
    item = world.get(id)
    if item is None or item not in stall.shelf:
        raise Refused("Somebody has had that already.")
    price, owner, kind = price_of(world, player, item), item.need(OnSale).owner, world.item(item)
    _check_can_buy(world, player, price, kind.bulk if kind else 0)
    item.drop(OnSale)
    world.move(item, player.id)
    name = world.name(item)
    if owner == player.id:
        turn.tell(f"You take back the {name}.")
        return
    pay(player, -price)
    if seller := world.get(owner):
        settle(stall, seller, name, price, world.name(player))
    else:
        stall.take(price)
    traded(stall, player, "bought", name, item.proto or "", price)


@command(
    "sell",
    "all {all:held}",
    "{number:number} {item:held}",
    "{item:held}",
    help="Sell something to whoever is buying here.",
    group="Trading",
    details="“Wares” shows what they would give you. The more of something a shop has bought, the "
    "less it gives for another, until some have gone. For something you made, you can get more by "
    "leaving it: see “help leaving things to be sold”.",
)
def sell(turn: Turn) -> None:
    world, player, stall = turn.world, turn.player, need_stall(turn)
    first = turn.entity("all" if turn.has("all") else "item")
    check_takes(stall, player, first)
    items = all_alike(world, player, first)
    if turn.has("number"):
        items = so_many(world, first, items, turn.number("number"))
    elif not turn.has("all"):
        items = [item for item in items if item is first]
    if not items:
        raise Refused("Take it off first.")
    offers = offers_for(stall, player, first, len(items))
    prices = _affordable(offers, stall.silver + int(number(world, player, "long_purse")))
    if not prices:
        raise Refused(
            f"{stall.keeper_name} can't pay that yet. "
            "There will be more silver when the next cart is in."
        )
    kind, name, total, count = world.item(first), world.name(first), sum(prices), len(prices)
    for item in items[:count]:
        _take_in(stall, item)
    stall.take(-total)
    pay(player, total)
    if count > 1 and kind:
        name = _several(kind, count)
    traded(stall, player, "sold", name, first.proto or "", total)
    if count < len(items):
        turn.tell(f"{stall.keeper_name} has no silver left for the rest.", "quiet")


def _affordable(prices: list[int], purse: int) -> list[int]:
    """As many of these prices, from the first, as a purse will stretch to."""
    return [
        price for price, total in zip(prices, accumulate(prices), strict=True) if total <= purse
    ]


def _take_in(stall: Stall, item: Entity) -> None:
    """Put what a shop has bought where others can buy it."""
    if not item.has(Unique):
        proto = item.proto or ""
        stall.stock[proto] = min(99, stall.stock.get(proto, 0) + 1)
        stall.world.destroy(item)
        return
    stall.display(item, OnSale())
    bought = stall.bought
    for old in bought[: max(0, len(bought) - SHELF)]:
        stall.world.destroy(old)
