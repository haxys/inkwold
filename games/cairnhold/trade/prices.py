"""What a shop asks and gives."""

from __future__ import annotations

from math import ceil

from engine.api import Entity, Refused, World, number, worth_of
from games.cairnhold.trade.definitions import OnSale
from games.cairnhold.trade.stalls import Stall

MARKUP, LEAST_MARKUP = 1.4, 1.05
OFFER, BEST_OFFER = 0.5, 0.85
"""What shops ask and give for each silver of worth, before and after all the haggling there is."""

GLUT, LEAST_WANTED = 0.94, 0.5
"""How much less a shop gives for each it is stuck with already, and the least that falls to."""


def asking(world: World, who: Entity, worth: int) -> int:
    """What a shop asks someone for a thing."""
    rate = max(LEAST_MARKUP, MARKUP - number(world, who, "haggle") / 100)
    return max(1, round(worth * rate))


def offering(world: World, who: Entity, worth: int) -> int:
    """What a shop gives someone for a thing."""
    return int(worth * min(BEST_OFFER, OFFER + number(world, who, "haggle") / 100))


def _stuck_with(stall: Stall, proto: str) -> int:
    """How many of something a shop has bought and not yet got rid of."""
    spare = stall.stock.get(proto, 0) - stall.shop.sells.get(proto, 0)
    return max(0, spare) + len([item for item in stall.bought if item.proto == proto])


def offers_for(stall: Stall, who: Entity, item: Entity, count: int) -> list[int]:
    """What a shop gives for each of several alike, one after another. It tires of them."""
    first = offering(stall.world, who, worth_of(stall.world, item))
    have = _stuck_with(stall, item.proto or "")
    wanted = (max(LEAST_WANTED, GLUT**n) for n in range(have, have + count))
    return [ceil(first * share) for share in wanted]


def takes(stall: Stall, who: Entity, item: Entity) -> bool:
    """Whether a shop would have something at any price."""
    world, kind = stall.world, stall.world.item(item)
    if kind is None or offering(world, who, worth_of(world, item)) < 1:
        return False
    return bool(set(kind.tags) & set(stall.shop.buys)) or number(world, who, "open_door") > 0


def check_takes(stall: Stall, who: Entity, item: Entity) -> None:
    """Stop here, and say so, if a shop has no use for something."""
    if not takes(stall, who, item):
        raise Refused(f"{stall.keeper_name} has no use for the {stall.world.name(item)}.")


def price_of(world: World, who: Entity, item: Entity) -> int:
    """What someone would pay for a thing on a shelf. Their own costs them nothing."""
    sale = item.get(OnSale)
    if sale and sale.owner:
        return 0 if sale.owner == who.id else sale.price
    return asking(world, who, worth_of(world, item))
