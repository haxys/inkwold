"""Stalls that players keep, and that go on selling while they are away."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from engine.api import (
    Entity,
    Refused,
    Row,
    Section,
    Span,
    Turn,
    World,
    capital,
    deeds,
    is_let_in,
    link,
    property_of,
    put_down,
    room_for,
    show_sheet,
    text,
)
from games.cairnhold.purse import Purse, pay, silver_of
from games.cairnhold.skills.growing import practise
from games.cairnhold.trade.definitions import TRADE, Priced
from games.cairnhold.trade.telling import say_traded
from games.cairnhold.wrought import stats

ROW = "stalls"
"""The tag of a room whose chests are stalls to sell from."""


@dataclass(frozen=True, slots=True)
class Stand:
    """One stall that somebody has taken."""

    world: World
    counter: Entity
    name: str
    owner: Entity

    @property
    def prices(self) -> dict[str, int]:
        return self.counter.need(Priced).prices

    @property
    def goods(self) -> list[Entity]:
        """What is on it with a price, oldest first."""
        return [item for item in self.world.items(self.counter.id) if item.id in self.prices]

    def sell(self, item: Entity, buyer: str) -> int:
        """Pay the owner for something. Returns what it cost."""
        price, name = self.prices.pop(item.id), self.world.name(item)
        pay(self.owner, price)
        self.owner.need(Purse).news.append(
            f"{buyer} bought your {name} from {self.name}. {price} silver is yours."
        )
        practise(self.world, self.owner, TRADE, 3 + min(20, price / 15))
        return price


def is_row(world: World, room: Entity | None) -> bool:
    """Whether a room is where people keep stalls."""
    place = world.place(room) if room else None
    return place is not None and ROW in place.tags


def every_stand(world: World) -> Iterator[Stand]:
    for room in world.of_kind("room"):
        yield from stands(world, room)


def stands(world: World, room: Entity) -> Iterator[Stand]:
    """Every stall in a room that is somebody's."""
    for counter in world.items(room.id) if is_row(world, room) else ():
        found = property_of(world, counter)
        deed = deeds(world).get(found[0]) if found else None
        owner = world.get(deed.owner) if deed else None
        if found and owner:
            yield Stand(world, counter, found[1].name, owner)


def show_stands(turn: Turn) -> None:
    """Show what is on every stall."""
    world, player = turn.world, turn.player
    sections = []
    for stand in stands(world, turn.here):
        rows = tuple(_row(stand, player, item) for item in stand.goods)
        note = "" if rows else "Nothing on it just now."
        sections.append(Section(f"{stand.name}: {world.name(stand.owner)}", rows, note))
    if not sections:
        sections = [Section("", (), "Nobody has taken a stall yet. “Home” shows what they cost.")]
    show_sheet(world, player, world.name(turn.here), sections, "wares")


def _row(stand: Stand, who: Entity, item: Entity) -> Row:
    what, price = stats(stand.world, item), stand.prices[item.id]
    words = text(f"{capital(what)}. " if what else "")
    way: tuple[Span, ...]
    if stand.owner is who:
        way = (text(f"You are asking {price}. "), link("Take it back", f"take #{item.id}"))
    else:
        way = (link(f"Buy for {price}", f"buy #{item.id}"),)
    return Row(stand.world.name(item).capitalize(), (words, *way))


def ware_names(world: World, room: Entity) -> dict[str, tuple[str, ...]]:
    """Everything on the stalls, by what it is called and whose it is."""
    return {
        item.id: (
            f"{world.name(item)} from {world.name(stand.owner)} for {stand.prices[item.id]}",
            world.name(item),
        )
        for stand in stands(world, room)
        for item in stand.goods
    }


def buy_from_stand(turn: Turn, id: str) -> None:
    world, player = turn.world, turn.player
    there = [(stand, item) for stand in stands(world, turn.here) for item in stand.goods]
    found = next((each for each in there if each[1].id == id), None)
    if found is None:
        raise Refused("Somebody has had that already.")
    stand, item = found
    if stand.owner is player:
        raise Refused("That is yours. “Take” it if you want it back.")
    short = stand.prices[id] - silver_of(player)
    if short > 0:
        raise Refused(f"That is {stand.prices[id]} silver, and you are {short} short.")
    if not room_for(world, player, item):
        raise Refused("You couldn't carry it.")
    price = stand.sell(item, world.name(player))
    pay(player, -price)
    world.move(item, player.id)
    say_traded(world, player, "bought", world.name(item), item.proto or "", price)


def put_on_stand(turn: Turn, item: Entity, price: int) -> None:
    """Put something on a stall of someone's own, or change what is asked for it."""
    world, player = turn.world, turn.player
    mine = [s for s in stands(world, turn.here) if _may_sell(world, player, s)]
    if not mine:
        raise Refused("You have no stall here. “Home” shows what they cost.")
    stand = next((s for s in mine if item.place == s.counter.id), None)
    if stand is None:
        stand = mine[0]
        if reason := put_down(world, player, item, stand.counter):
            raise Refused(reason)
    there = {each.id for each in world.items(stand.counter.id)}
    for id in [id for id in stand.prices if id not in there]:
        del stand.prices[id]
    stand.prices[item.id] = price
    turn.tell(f"You ask {price} silver for the {world.name(item)}.")


def _may_sell(world: World, who: Entity, stand: Stand) -> bool:
    found = property_of(world, stand.counter)
    return found is not None and is_let_in(world, deeds(world).get(found[0]), who)
