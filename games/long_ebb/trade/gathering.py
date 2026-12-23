"""Taking what grows or washes up."""

from __future__ import annotations

from collections.abc import Sequence

from engine.api import Item, Match, Missing, Reader, Slot, Taken, Turn, Word, command, could_hold
from games.long_ebb.trade.counter import find_ware, wares_here
from games.long_ebb.trade.stock import name_of, put, shelf, shop_in


def _find_crop(reader: Reader, query: Sequence[Word]) -> Match:
    """Something that is gathered here, as against bought."""
    found = shop_in(reader.world, reader.here)
    said = " ".join(w.raw for w in query if w.low not in {"the", "a", "an", "some"})
    if found is None:
        return Missing(f"There's no “{said}” here to gather.")
    match = find_ware(reader, query)
    if isinstance(match, Missing) and found[1].wild:
        return Missing(f"There's no “{said}” here to gather. “Wares” shows what there is.")
    return match


CROP = Slot(
    "crop",
    "something that grows or washes up here",
    _find_crop,
    lambda reader: [name_of(reader.world, ref) for ref in wares_here(reader)],
)


@command(
    "gather",
    "{ware:crop}",
    help="Collect something that grows or washes up here.",
    verbs=["forage", "harvest", "dig", "dig up", "cut", "pick", "collect"],
    group="Trade",
    details="What you take is gone until more grows or the tide brings it. Others live off the "
    "same ground.",
)
def gather(turn: Turn) -> None:
    world, player = turn.world, turn.player
    found = shop_in(world, turn.here)
    if found is None or not found[1].wild:
        turn.tell("That belongs to somebody. You could buy it.")
        return
    item = turn.text("ware")
    definition = world.content.need(Item, item)
    if not shelf(world, found[0]).get(item, 0):
        turn.tell(f"There's no {definition.name} to be had here just now.")
    elif not could_hold(world, player, definition):
        turn.warn("That's more than you can carry with the rest.")
    else:
        put(world, found[0], item, -1)
        got = world.spawn(item, player.id)
        world.emit(Taken(actor=player.id, item=got.id, place=turn.here.id))
