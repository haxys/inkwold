"""Buying and selling over a counter."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from engine.api import (
    Component,
    Entity,
    Event,
    Item,
    Line,
    Match,
    Missing,
    Reader,
    Slot,
    Turn,
    View,
    Word,
    World,
    asleep,
    best_named,
    capital,
    carried,
    command,
    could_hold,
    key_words,
    leaning_on,
    link,
    listing,
    one_of,
    pluralise,
    score,
    speak,
    text,
)
from games.long_ebb.compact.clauses import measure
from games.long_ebb.trade.definitions import Shop
from games.long_ebb.trade.making import holdups
from games.long_ebb.trade.prices import asking, levy, offer, price
from games.long_ebb.trade.purse import pay, purse
from games.long_ebb.trade.stock import counted, name_of, put, shelf, shop_in

FUND = "works_fund"


@dataclass(slots=True)
class Ration(Component):
    day: int = 0
    bought: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class Traded(Event):
    """Goods changed hands over a counter."""

    kind = "traded"
    item: str
    count: int
    price: int
    way: str


def wares_here(reader: Reader) -> list[str]:
    found = shop_in(reader.world, reader.here)
    return list(found[1].wares) if found else []


def find_ware(reader: Reader, query: Sequence[Word]) -> Match:
    world, wares = reader.world, wares_here(reader)
    if not wares:
        return Missing("Nobody is selling anything here.")
    named = (
        (ref, [item.name, *item.nouns, item.plural])
        for ref in wares
        if (item := world.content.find(Item, ref))
    )
    return one_of(
        best_named(key_words(query), named),
        lambda ref: (name_of(world, ref), name_of(world, ref)),
        "They don't deal in that here. “Wares” shows what they do.",
    )


WARE = Slot(
    "ware",
    "something sold here",
    find_ware,
    lambda reader: [name_of(reader.world, ref) for ref in wares_here(reader)],
)


def _open(turn: Turn) -> tuple[str, Shop] | None:
    """The shop here, if there is one and someone is minding it. Otherwise says why not."""
    found = shop_in(turn.world, turn.here)
    reason = _shut(turn.world, turn.here, *found) if found else "Nobody is trading here."
    if reason:
        turn.tell(reason)
        return None
    return found


def _shut(world: World, room: Entity, ref: str, shop: Shop) -> str:
    """Why nobody will be served here now, or an empty string."""
    if shop.wild:
        left = [name_of(world, item) for item, count in shelf(world, ref).items() if count]
        what = f"You could gather {listing(left)}." if left else "It has been picked clean for now."
        return f"Nothing is for sale here. {what}"
    if not shop.keeper:
        return ""
    keeper = world.npc(shop.keeper)
    if keeper is None or keeper.place != room.id:
        return f"{world.name(keeper) if keeper else 'The keeper'} isn't here to serve you."
    if asleep(world, keeper):
        return f"{world.name(keeper)} is asleep. The shop opens when they wake."
    return ""


@command(
    "wares",
    help="See what is for sale here, how much is left, and the price today.",
    verbs=["shop", "prices", "browse", "list", "stock", "what is for sale"],
    group="Trade",
)
def wares(turn: Turn) -> None:
    found = _open(turn)
    if found is None:
        return
    world, (ref, shop) = turn.world, found
    for item, ware in shop.wares.items():
        left = shelf(world, ref).get(item, 0)
        name, cost = name_of(world, item), price(world, ref, item, turn.player)
        amount = "none left" if not left else f"{left} left"
        if left and left <= ware.usual // 3:
            amount += ", running short"
        spans = [link(name, f"buy {name}") if left else text(name), text(f": {cost}, {amount}. ")]
        spans.append(text(f"They pay {offer(world, ref, item)}."))
        turn.show(Line("ware", spans))


@command(
    "buy",
    "{ware:ware}",
    "{number:number} {ware:ware}",
    help="Buy something here.",
    verbs=["purchase", "order"],
    group="Trade",
    details="Prices rise as a shelf empties and fall in a glut. People who like you shave a "
    "little off.",
)
def buy(turn: Turn) -> None:
    found = _open(turn)
    if found is None:
        return
    world, player, ref = turn.world, turn.player, found[0]
    item = turn.text("ware")
    count = max(1, min(20, turn.number("number"))) if turn.has("number") else 1
    bought = spent = 0
    while bought < count:
        asked = asking(world, ref, item, player)
        due = levy(world, asked)
        if reason := _no_sale(world, player, ref, item, asked + due):
            turn.warn(reason)
            break
        put(world, ref, item, -1)
        eaten = player.need(Ration).bought
        eaten[item] = eaten.get(item, 0) + 1
        pay(player, -asked - due)
        _collect(world, due)
        world.spawn(item, player.id)
        bought, spent = bought + 1, spent + asked + due
    if bought:
        _trade(turn, item, bought, spent, "buy")


def _no_sale(world: World, player: Entity, shop: str, item: str, cost: int) -> str:
    """Why someone can't have one more of something, or an empty string."""
    definition = world.content.need(Item, item)
    if not shelf(world, shop).get(item, 0):
        return f"There's no {definition.name} left."
    if _rationed(world, player, definition, item):
        return f"The ration is {measure(world, 'ration')} a day, and you've had yours."
    if cost > purse(player):
        return f"That costs {cost}, and you have {purse(player)}."
    if not could_hold(world, player, definition):
        return "That's more than you can carry with the rest."
    return ""


def _collect(world: World, due: int) -> None:
    """Put a levy towards the town's works."""
    if due:
        held = world.state.vars.get(FUND, 0)
        world.state.vars[FUND] = (held if isinstance(held, int) else 0) + due


def _trade(turn: Turn, item: str, count: int, price: int, way: str) -> None:
    who, where = turn.player.id, turn.here.id
    turn.world.emit(Traded(actor=who, place=where, item=item, count=count, price=price, way=way))


def _rationed(world: World, player: Entity, item: Item, ref: str) -> bool:
    limit = measure(world, "ration")
    if limit is None or "staple" not in item.tags:
        return False
    ration = player.need(Ration)
    if ration.day != world.day:
        ration.day, ration.bought = world.day, {}
    return ration.bought.get(ref, 0) >= limit


@command(
    "sell",
    "all|everything",
    "{item:held}",
    "all {item:held}",
    "{number:number} {item:held}",
    "{item:held} to {who:npc}",
    "all {item:held} to {who:npc}",
    "{number:number} {item:held} to {who:npc}",
    help="Sell something here.",
    group="Trade",
    details="A shop only takes the kinds of thing it deals in, and pays more for what it is "
    "short of. “sell all” with a name sells every one you carry, and on its own everything they "
    "will take.",
)
def sell(turn: Turn) -> None:
    found = _open(turn)
    if found is None:
        return
    world, (ref, shop) = turn.world, found
    if turn.has("who") and turn.entity("who").proto != shop.keeper:
        keeper = world.npc(shop.keeper) if shop.keeper else None
        turn.tell(f"It's {world.name(keeper) if keeper else 'nobody you can see'} who buys here.")
    elif turn.has("item"):
        _sell_some(turn, ref, shop)
    else:
        _sell_everything(turn, ref, shop)


def _sell_everything(turn: Turn, ref: str, shop: Shop) -> None:
    world, player = turn.world, turn.player
    kinds = [item for item in shop.wares if carried(world, player, item)]
    kinds.sort(key=lambda item: world.content.need(Item, item).capacity)  # Bags last.
    for item in kinds:
        _hand_over(turn, ref, item, carried(world, player, item))
    if not kinds:
        turn.tell("You have nothing they deal in. “Wares” shows what they do.")


def _sell_some(turn: Turn, ref: str, shop: Shop) -> None:
    """Sell the thing they named, or as many of its kind as they said."""
    thing = turn.entity("item")
    item = thing.proto or ""
    if item not in shop.wares:
        turn.tell(f"They don't buy {pluralise(turn.world.name(thing))} here.")
        return
    goods = [thing]
    if turn.has("number"):
        goods = carried(turn.world, turn.player, item)[: turn.number("number")]
    elif turn.raw.lower().split()[1:2] == ["all"]:
        goods = carried(turn.world, turn.player, item)
    if goods:
        _hand_over(turn, ref, item, goods)
    else:
        turn.tell("Then you sell nothing.")


def _hand_over(turn: Turn, ref: str, item: str, goods: Sequence[Entity]) -> None:
    """Hand goods of one kind over the counter, each for a little less than the last."""
    world, player = turn.world, turn.player
    earned = sold = 0
    for each in goods:
        reason = leaning_on(world, player, each)
        if world.items(each.id):
            reason = f"There is something in the {world.name(each)}. Empty it first."
        if reason:
            turn.warn(reason)
            break
        sold += 1
        earned += offer(world, ref, item)
        put(world, ref, item)
        world.destroy(each)
    if sold:
        pay(player, earned)
        _trade(turn, item, sold, earned, "sell")


def narrate_trade(event: Traded, view: View) -> Line | None:
    what = counted(view.world, event.item, event.count)
    if view.is_reader(event.actor):
        words = f"{{actor {event.way}}} {what} for {event.price}."
    else:
        words = f"{{actor {event.way}}} {what}."
    return view.line(event, words, "action")


def answer(world: World, player: Entity, npc: Entity, topic: str) -> bool:
    """Let shopkeepers talk about their goods, including why there are none."""
    said = [w for w in topic.lower().split() if w not in {"the", "price", "of", "a"}]
    kept = [
        (ref, shop) for ref, shop in world.content.all(Shop).items() if shop.keeper == npc.proto
    ]
    for ref, item in ((ref, item) for ref, shop in kept for item in shop.wares):
        definition = world.content.find(Item, item)
        names = [definition.name, *definition.nouns] if definition else []
        if said and score(said, names, False) >= 4 * len(said):
            speak(world, npc, player, _patter(world, ref, item, player))
            return True
    return False


def _patter(world: World, ref: str, item: str, player: Entity) -> str:
    left, cost = shelf(world, ref).get(item, 0), price(world, ref, item, player)
    words = f"{name_of(world, item).capitalize()}? {cost} today, and I've {left or 'none'} left."
    why = next(holdups(world, item), "")
    return words + (f" {capital(why)}." if why else "")
