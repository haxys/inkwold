"""What a builder writes to give a town an economy."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from engine.api import Conditions, ContentType, Definition, ItemRef, NpcRef, Part, Ref, RoomRef

ShopRef = Annotated[str, Ref("shop")]


class Ware(Part):
    """What a shop deals in, and how much of it is normal."""

    price: int = Field(ge=1, description="The price when stock is at its usual level.")
    usual: int = Field(ge=1, description="How many are normally on the shelf.")


class Shop(Definition):
    """A place where goods are kept, bought and sold."""

    room: RoomRef
    """Where it trades."""
    keeper: NpcRef | None = Field(default=None, description="Leave out for an open store.")
    wares: dict[ItemRef, Ware]
    """What it deals in."""
    wild: bool = Field(default=False, description="Goods are gathered here, not bought and sold.")


class Recipe(Definition):
    """Work that turns some goods into others."""

    title: str = Field(description="What the work is: 'baking bread'.")
    shop: ShopRef
    """Whose shelves it draws on and fills."""
    worker: NpcRef | None = None
    """Who has to be there for it to happen."""
    uses: dict[ItemRef, int] = Field(default_factory=dict)
    """What is used up each time."""
    makes: dict[ItemRef, int]
    """What comes of it."""
    every: int = Field(ge=5, description="Minutes between batches.")
    wage: int = Field(default=0, ge=0, description="What a player earns for doing a batch.")
    when: Conditions = ()
    lack: str = Field(default="", description="Said when 'when' does not hold.")


class Haul(Definition):
    """Goods someone carries from one shop to another as they go about their day."""

    carrier: NpcRef
    """Who carries it."""
    source: ShopRef = Field(alias="from")
    """The shop it is taken from."""
    to: ShopRef
    """The shop it is taken to."""
    item: ItemRef
    """What is carried."""
    load: int = Field(ge=1, description="The most they carry at once.")


TYPES = (
    ContentType(
        "shop",
        Shop,
        "shops.yaml",
        "A place that keeps, buys and sells goods.",
        "room: {room}\nwares:\n  common.bread: {price: 3, usual: 8}\n",
    ),
    ContentType(
        "recipe",
        Recipe,
        "recipes.yaml",
        "Work that turns some goods into others.",
        "title: baking\nshop: {shop}\nmakes: {common.bread: 4}\nevery: 60\n",
    ),
    ContentType(
        "haul",
        Haul,
        "hauls.yaml",
        "Goods someone carries between two shops.",
        "carrier: {npc}\nfrom: {shop}\nto: {shop}\nitem: common.bread\nload: 4\n",
    ),
)
