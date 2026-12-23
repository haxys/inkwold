"""What is on the shelves."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import Field

from engine.api import (
    Component,
    Condition,
    Effect,
    Entity,
    Item,
    ItemRef,
    RuleContext,
    World,
    article,
)
from games.long_ebb.trade.definitions import Shop, ShopRef


@dataclass(slots=True)
class Shelf(Component):
    stock: dict[str, int] = field(default_factory=dict)


def shop_in(world: World, room: Entity) -> tuple[str, Shop] | None:
    shops: dict[str, str] = world.content.cached(
        "shops", lambda content: {shop.room: ref for ref, shop in content.all(Shop).items()}
    )
    ref = shops.get(room.proto or "")
    return (ref, world.content.need(Shop, ref)) if ref else None


def shelf(world: World, shop: str) -> dict[str, int]:
    definition = world.content.find(Shop, shop)
    room = world.room(definition.room) if definition else None
    return room.need(Shelf).stock if room else {}


def fill_shelves(world: World) -> None:
    """Give new shops and new wares their usual stock."""
    for shop in world.content.all(Shop).values():
        room = world.room(shop.room)
        if room:
            for item, ware in shop.wares.items():
                room.need(Shelf).stock.setdefault(item, ware.usual)


def name_of(world: World, item: str) -> str:
    definition = world.content.find(Item, item)
    return definition.name if definition else item


def put(world: World, shop: str, item: str, count: int = 1) -> None:
    """Put goods on a shelf, or take them off it with a number below 0."""
    stock = shelf(world, shop)
    stock[item] = max(0, stock.get(item, 0) + count)


def counted(world: World, item: str, count: int) -> str:
    """So many of something, in words: *a loaf of bread*, *2 loaves of bread*."""
    definition = world.content.find(Item, item)
    if definition is None:
        return "something"
    if count == 1:
        return article(definition.name)
    return f"{count} {definition.plural_name}"


class Stocks(Condition):
    """A shop has at least this many of something."""

    shop: ShopRef = Field(description="Which shop.")
    item: ItemRef
    at_least: int = Field(default=1, ge=0)
    """How many there must be."""

    def test(self, ctx: RuleContext) -> bool:
        return shelf(ctx.world, self.shop).get(self.item, 0) >= self.at_least


class Consume(Effect):
    """Use up some of a shop's stock, as an NPC eating does."""

    shop: ShopRef = Field(description="Which shop.")
    item: ItemRef
    count: int = Field(default=1, ge=1)

    def apply(self, ctx: RuleContext) -> None:
        put(ctx.world, self.shop, self.item, -self.count)


class Supply(Effect):
    """Add to a shop's stock."""

    shop: ShopRef = Field(description="Which shop.")
    item: ItemRef
    count: int = Field(default=1, ge=1)

    def apply(self, ctx: RuleContext) -> None:
        put(ctx.world, self.shop, self.item, self.count)
