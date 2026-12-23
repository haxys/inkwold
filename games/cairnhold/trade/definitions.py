"""Shops as they are written, and what they have today."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import Field

from engine.api import Component, Definition, Event, ItemRef, NpcRef

TRADE = "craft.trade"


class Shop(Definition):
    """Someone who buys and sells."""

    name: str
    """What it is called."""
    keeper: NpcRef
    """Who runs it. It is open wherever they are, while they are awake."""
    sells: dict[ItemRef, int] = Field(default_factory=dict)
    """What each cart brings them, and how many."""
    buys: tuple[str, ...] = ()
    """Tags of the things they will take."""
    silver: int = Field(default=150, ge=0, le=100_000)
    """What they have to spend each day."""


@dataclass(slots=True)
class Market(Component):
    """Every shop's silver and stock."""

    silver: dict[str, int] = field(default_factory=dict)
    stock: dict[str, dict[str, int]] = field(default_factory=dict)


@dataclass(slots=True)
class OnSale(Component):
    """Something is standing on a shop's shelf."""

    owner: str = ""
    """The player who left it, or nobody if the shop bought it."""
    price: int = 0
    """What the owner asks."""


@dataclass(slots=True)
class Priced(Component):
    """A player's stall: what is asked for each thing on it."""

    prices: dict[str, int] = field(default_factory=dict)
    """Item id to silver."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Traded(Event):
    """Something was bought from or sold to a shop. ``how`` is bought, sold or left."""

    kind = "traded"
    how: str
    name: str
    proto: str
    silver: int
    shop: str
    """The shop, or nothing if it was a player's stall."""
