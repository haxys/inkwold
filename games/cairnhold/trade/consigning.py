"""Leaving things to be sold, and the townspeople who buy them."""

from __future__ import annotations

from engine.api import Entity, Refused, Turn, command, has_on_them, worth_of
from games.cairnhold.purse import Purse, pay
from games.cairnhold.skills.definitions import START, skill_of
from games.cairnhold.skills.growing import practise
from games.cairnhold.trade.definitions import TRADE, OnSale
from games.cairnhold.trade.prices import check_takes
from games.cairnhold.trade.stalls import Stall, need_stall
from games.cairnhold.trade.stands import is_row, put_on_stand
from games.cairnhold.trade.telling import traded

KEEPERS_SHARE = 0.1
OWN = 5
"""How many things one person may leave at a shop, to begin with."""

ROOM_EVERY = 5
"""How many points of Trade earn someone room for one more thing on a shelf."""


def room_on_shelf(who: Entity) -> int:
    """How many of someone's own things a shop will stand on its shelf."""
    return OWN + (skill_of(who, TRADE) - START) // ROOM_EVERY


def settle(stall: Stall, owner: Entity, name: str, price: int, buyer: str) -> None:
    """Pay someone for what they left to be sold."""
    share = max(1, round(price * (1 - KEEPERS_SHARE)))
    pay(owner, share)
    owner.need(Purse).news.append(
        f"{buyer} bought your {name} from {stall.keeper_name}. {share} silver is yours."
    )
    practise(stall.world, owner, TRADE, 3 + min(20, price / 15))


@command(
    "leave",
    "{item:held} for {number:number}",
    "{item:lying} for {number:number}",
    help="Leave something at a shop, or on a stall of yours, to be sold at your price.",
    verbs=["consign", "put up"],
    group="Trading",
    details="Townspeople and travellers buy it if the price is fair, and other players can too. "
    "The keeper takes a tenth. You are told when it sells, and can “buy” it to take it back.",
)
def leave(turn: Turn) -> None:
    world, player, item = turn.world, turn.player, turn.entity("item")
    price = turn.number("number")
    if not 1 <= price <= 100_000:
        raise Refused("Name a price in silver.")
    if world.is_worn(item):
        raise Refused("Take it off first.")
    if is_row(world, turn.here):
        put_on_stand(turn, item, price)
        return
    stall = need_stall(turn)
    if not has_on_them(world, player, item):
        raise Refused("Pick it up first.")
    check_takes(stall, player, item)
    mine = [each for each in stall.shelf if each.need(OnSale).owner == player.id]
    if len(mine) >= (room := room_on_shelf(player)):
        raise Refused(
            f"There's only room for {room} of your things here. Better traders are given more."
        )
    stall.display(item, OnSale(player.id, price))
    traded(stall, player, "left", world.name(item), item.proto or "", price)
    if price > worth_of(world, item) * 1.5:
        turn.tell(f"{stall.keeper_name} looks at the price, and at you. It may be here a while.")
