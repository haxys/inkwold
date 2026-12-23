"""Seeing what a shop has, and what it would take."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator

from engine.api import (
    Entity,
    Item,
    Reader,
    Row,
    Section,
    Span,
    Turn,
    Unique,
    World,
    capital,
    choice_slot,
    command,
    link,
    show_sheet,
    text,
    worth_of,
)
from games.cairnhold.purse import silver_of
from games.cairnhold.trade.definitions import OnSale
from games.cairnhold.trade.prices import asking, offers_for, price_of, takes
from games.cairnhold.trade.stalls import Stall, need_stall, stall_here
from games.cairnhold.trade.stands import is_row, show_stands, ware_names
from games.cairnhold.wrought import Made, stats, stats_of


@command(
    "wares",
    help="See what is for sale here, and what they would give you for your things.",
    verbs=["shop", "trade", "browse", "prices", "goods"],
    group="Trading",
    details="A shop has only so much silver, and gets more with each cart that comes in.",
)
def wares(turn: Turn) -> None:
    if is_row(turn.world, turn.here):
        show_stands(turn)
        return
    world, player, stall = turn.world, turn.player, need_stall(turn)
    mine, theirs = silver_of(player), stall.silver
    note = f"You have {mine} silver. {stall.keeper_name} has {theirs} to spend."
    sections = [Section("For sale", tuple(_stock_rows(stall, player)), note)]
    if shelf := tuple(_shelf_row(world, player, item) for item in stall.shelf):
        sections.append(Section("One of a kind", shelf))
    yours = tuple(_your_rows(stall, player))
    sections.append(Section("They would buy", yours, "" if yours else "Nothing you have with you."))
    show_sheet(world, player, stall.shop.name, sections, "wares")


def _stock_rows(stall: Stall, who: Entity) -> Iterator[Row]:
    """What there are several of, the cheapest first."""
    found = ((stall.world.content.find(Item, ref), count) for ref, count in stall.stock.items())
    there = [(kind, count) for kind, count in found if kind and count > 0]
    for kind, count in sorted(there, key=lambda each: each[0].worth):
        what = f"{stats_of(kind.lends)}. " if kind.lends else ""
        price = asking(stall.world, who, kind.worth)
        yield Row(kind.name.capitalize(), (text(f"{what}{count} left. "), _buy(kind.name, price)))


def _buy(what: str, price: int) -> Span:
    return link(f"Buy for {price}", f"buy #{what}" if what.startswith("item/") else f"buy {what}")


def _shelf_row(world: World, who: Entity, item: Entity) -> Row:
    unique, sale = item.get(Unique), item.get(OnSale)
    what = stats(world, item)
    words = f"{capital(what)}. " if what else ""
    words += f"{unique.note} " if unique and unique.note else ""
    if sale and sale.owner == who.id:
        spans = (
            text(f"{words}You are asking {sale.price}. "),
            link("Take it back", f"buy #{item.id}"),
        )
    else:
        spans = (text(words), _buy(item.id, price_of(world, who, item)))
    return Row(world.name(item).capitalize(), spans)


def _your_rows(stall: Stall, who: Entity) -> Iterator[Row]:
    """What someone has that the shop would buy, with things that are alike together."""
    world, seen = stall.world, set[str]()
    for item in world.items(who.id):
        if item.id in seen or world.is_worn(item) or not takes(stall, who, item):
            continue
        same = all_alike(world, who, item)
        seen.update(each.id for each in same)
        prices = offers_for(stall, who, item, len(same))
        spans = [link(f"Sell for {prices[0]}", f"sell #{item.id}")]
        if len(same) > 1:
            every = link(f"sell all {len(same)} for {sum(prices)}", f"sell all #{item.id}")
            spans += [text(", or "), every]
        yield Row(world.name(item).capitalize(), tuple(spans))


def all_alike(world: World, who: Entity, item: Entity) -> list[Entity]:
    """Everything someone could hand over that is just like something they have."""
    return [i for i in world.items(who.id) if _same(world, i, item) and not world.is_worn(i)]


def _same(world: World, one: Entity, other: Entity) -> bool:
    return (
        one.proto == other.proto
        and world.name(one) == world.name(other)
        and worth_of(world, one) == worth_of(world, other)
    )


def _told_apart(world: World, who: Entity, thing: Entity) -> str:
    """A name for one of several with the same name: by who made it, and what it costs."""
    made = thing.get(Made)
    maker = f" by {made.maker}" if made and made.maker else ""
    price = price_of(world, who, thing)
    return f"{world.name(thing)}{maker}" + (f" for {price}" if price else ", which is yours")


def _choices(reader: Reader) -> dict[str, tuple[str, ...]]:
    """Everything there might be here, sold out or not, so that the answer can say which."""
    world, player = reader.world, reader.player
    if is_row(world, reader.here):
        return ware_names(world, reader.here)
    stall = stall_here(world, player)
    if stall is None:
        return {}
    choices: dict[str, tuple[str, ...]] = {}
    for item in dict.fromkeys((*stall.stock, *stall.shop.sells)):
        if kind := world.content.find(Item, item):
            choices[item] = (kind.name, *kind.nouns, kind.plural_name)
    names = Counter(world.name(thing) for thing in stall.shelf)
    for thing in stall.shelf:
        name = world.name(thing)
        taken = names[name] > 1 or any(name == given[0] for given in choices.values())
        choices[thing.id] = (_told_apart(world, player, thing), name) if taken else (name,)
    return choices


WARE = choice_slot("ware", "something for sale here", _choices, "There's no “{}” for sale here.")
