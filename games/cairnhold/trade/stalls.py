"""A shop as someone standing at it finds it: who keeps it, and what it has today."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from engine.api import Entity, Refused, Turn, World, asleep, npc_id
from games.cairnhold.trade.definitions import Market, OnSale, Shop


@dataclass(frozen=True, slots=True)
class Stall:
    """One shop, with its share of the market."""

    world: World
    ref: str
    shop: Shop

    @property
    def keeper(self) -> Entity | None:
        """Who runs it, wherever they are."""
        return self.world.get(npc_id(self.shop.keeper))

    @property
    def keeper_name(self) -> str:
        """What its keeper is called."""
        return self.world.name(npc_id(self.shop.keeper))

    @property
    def silver(self) -> int:
        """What it has left to spend today."""
        return self.world.part(Market).silver.get(self.ref, 0)

    @property
    def stock(self) -> dict[str, int]:
        """How many it has of each thing it sells by the dozen."""
        return self.world.part(Market).stock.setdefault(self.ref, {})

    @property
    def shelf(self) -> list[Entity]:
        """The things standing on its shelf, each unlike any other."""
        return [i for i in self.world.items(npc_id(self.shop.keeper)) if i.has(OnSale)]

    @property
    def bought(self) -> list[Entity]:
        """What is on its shelf because it bought it, oldest first."""
        return [item for item in self.shelf if not item.need(OnSale).owner]

    def take(self, silver: int) -> None:
        """Put silver in its purse, or with a negative amount take some out."""
        self.world.part(Market).silver[self.ref] = self.silver + silver

    def display(self, item: Entity, sale: OnSale) -> None:
        """Stand something on its shelf."""
        item.put(sale)
        self.world.move(item, npc_id(self.shop.keeper))


def every_stall(world: World) -> Iterator[Stall]:
    for ref, shop in world.content.all(Shop).items():
        yield Stall(world, ref, shop)


def stalls_here(world: World, who: Entity) -> Iterator[Stall]:
    """Every shop whose keeper is where someone is, awake or not."""
    for stall in every_stall(world):
        if stall.keeper and stall.keeper.place == who.place:
            yield stall


def stall_here(world: World, who: Entity) -> Stall | None:
    """The shop someone could buy from where they are. One whose keeper is up comes first."""
    here = list(stalls_here(world, who))
    return next(
        (s for s in here if s.keeper and not asleep(world, s.keeper)), next(iter(here), None)
    )


def need_stall(turn: Turn) -> Stall:
    """The shop here, waking its keeper if need be. Without one, the player is told so.

    A night lasts more than half an hour, which is too long to keep anybody waiting for a sword.
    """
    stall = stall_here(turn.world, turn.player)
    if stall is None:
        raise Refused("Nobody here is buying or selling.")
    if stall.keeper and asleep(turn.world, stall.keeper):
        turn.tell(f"{stall.keeper_name} opens one eye, and deals with you.", "quiet")
    return stall
