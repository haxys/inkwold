"""Trades: two players each say what they will hand over, and nothing moves until both agree."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from engine.play.carrying import bulk_of, has_on_them, load_of, strength_of
from engine.play.panels import Row
from engine.play.parsing.commands import Refused, Turn, command
from engine.play.parsing.reader import Reader
from engine.play.parsing.slots import choice_slot
from engine.play.sheets import Section, show_sheet
from engine.play.view import View
from engine.text import Line, Span, link, listing, mention, text
from engine.world.entity import Component, Entity
from engine.world.events import Event, Left, Moved
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

A_MOMENT = 3
"""How many ticks someone has to notice a change before they can agree to it."""


@dataclass(slots=True)
class Bargain(Component):
    """One side of a trade: what a player would hand over, and whether they are content."""

    partner: str = ""
    """The id of the player they want to trade with. It is on once each names the other."""
    items: list[str] = field(default_factory=list)
    money: int = 0
    agreed: bool = False
    changed: int = 0
    """The tick they last changed their side."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Swapped(Event):
    """Two players exchanged things."""

    kind = "swapped"
    memorable = True
    target: str
    """The id of the other player."""


def _narrate(event: Swapped, view: View) -> Line:
    return view.line(event, "{actor} and {target} shake hands on a trade.", target=event.target)


@dataclass(frozen=True, slots=True)
class Side:
    """One player's side of a trade that is on."""

    world: World
    who: Entity
    bargain: Bargain

    @property
    def name(self) -> str:
        return self.world.name(self.who)

    @property
    def items(self) -> list[Entity]:
        """What they have put up and still have on them."""
        there = (self.world.get(id) for id in self.bargain.items)
        return [item for item in there if item and has_on_them(self.world, self.who, item)]

    def offer(self) -> list[str]:
        """What they would hand over, in words."""
        things = [self.world.label(item) for item in self.items]
        if self.bargain.money and self.world.game.money:
            things.append(self.world.game.money.say(self.bargain.money))
        return things

    def fault(self, other: Side) -> str:
        """Why their side can't be handed over now, or nothing."""
        world, money = self.world, self.world.game.money
        if len(self.items) < len(self.bargain.items):
            return f"{self.name} no longer has everything that was offered."
        if self.bargain.money and (not money or money.has(self.who) < self.bargain.money):
            return f"{self.name} no longer has that much."
        for item in self.items:
            if reason := world.game.refusal("give", world, self.who, item, other.who.id):
                return f"{self.name} can't hand over the {world.name(item)}. {reason}"
        return "" if self._could_carry(other) else f"{self.name} couldn't carry it all."

    def _could_carry(self, other: Side) -> bool:
        """Whether they could carry what they would have afterwards."""
        world, given = self.world, self.items
        coming = [item for item in other.items if not _inside_another(world, item, other.items)]
        going = [item for item in given if not _inside_another(world, item, given)]
        load = load_of(world, self.who) + sum(bulk_of(world, item) for item in coming)
        load -= sum(bulk_of(world, item) for item in going)
        kept = [item for item in world.items(self.who.id) if item not in given]
        bags = [kind.capacity for item in kept + coming if (kind := world.item(item))]
        return load <= strength_of(world, self.who) + max(bags, default=0)


def _inside_another(world: World, item: Entity, others: list[Entity]) -> bool:
    return any(each is not item and has_on_them(world, each, item) for each in others)


def sides(world: World, who: Entity) -> tuple[Side, Side] | None:
    """Both sides of the trade someone is in, theirs first, if it is still on."""
    mine = who.get(Bargain)
    other = world.get(mine.partner) if mine else None
    theirs = other.get(Bargain) if other else None
    if not mine or not other or not theirs or theirs.partner != who.id:
        return None
    if other not in world.around(who):
        return None
    return Side(world, who, mine), Side(world, other, theirs)


def _need_sides(turn: Turn) -> tuple[Side, Side]:
    both = sides(turn.world, turn.player)
    if both is None:
        raise Refused("You aren't trading with anyone. Begin with “deal with” and their name.")
    return both


# --- Commands ---------------------------------------------------------------------------------


@command(
    "deal with",
    "{who:character}",
    help="Trade with another player here. Nothing changes hands until you both agree.",
    verbs=["trade with", "barter with", "swap with"],
    group="Things",
    details="Each of you adds what you would hand over. When you both agree to exactly what is "
    "there, it is all exchanged at once.",
)
def deal_with(turn: Turn) -> None:
    world, player, who = turn.world, turn.player, turn.entity("who")
    if who.kind != "player":
        raise Refused(f"{world.name(who)} doesn't trade that way.")
    if current := sides(world, player):
        if current[1].who is who:
            _show(current)
            return
        raise Refused(f"You are trading with {current[1].name}. “Deal stop” ends that.")
    if sides(world, who):
        raise Refused(f"{world.name(who)} is trading with somebody else.")
    player.put(Bargain(who.id))
    if both := sides(world, player):
        for side in (both, both[::-1]):
            _show(side)
        return
    turn.tell(f"You ask {world.name(who)} to trade.")
    name = world.name(player)
    asked: list[Span] = [
        mention(name, player.id, player.kind),
        text(" would like to trade with you. "),
        link("Trade", f"deal with {name}"),
    ]
    world.show(who, Line("told", asked, "notice"))


@command(
    "deal",
    help="See what you and the other player would each hand over.",
    verbs=["deal show"],
    group="Things",
)
def deal(turn: Turn) -> None:
    _show(_need_sides(turn))


@command(
    "deal add",
    "{item:held}",
    "{sum:sum}",
    help="Put something you carry, or money, into the trade you are making.",
    verbs=["deal offer"],
    group="Things",
)
def deal_add(turn: Turn) -> None:
    both = mine, _ = _need_sides(turn)
    world, money = turn.world, turn.world.game.money
    if turn.has("sum"):
        amount = turn.number("sum")
        if money and money.has(turn.player) < amount:
            raise Refused(f"You have only {money.say(money.has(turn.player))}.")
        mine.bargain.money = amount
    else:
        item = turn.entity("item")
        if world.is_worn(item):
            raise Refused("Take it off first.")
        if item.id in mine.bargain.items:
            raise Refused("That is in it already.")
        mine.bargain.items.append(item.id)
    _changed(both)


OFFERED = choice_slot(
    "offered",
    "something you have put into a trade",
    lambda reader: _offered(reader),
    "You haven't put “{}” into the trade.",
)


def _offered(reader: Reader) -> dict[str, tuple[str, ...]]:
    both, money = sides(reader.world, reader.player), reader.world.game.money
    if both is None:
        return {}
    named: dict[str, tuple[str, ...]] = {
        item.id: (reader.world.name(item),) for item in both[0].items
    }
    if both[0].bargain.money and money:
        named["money"] = (money.say(both[0].bargain.money), "money", *money.units)
    return named


@command(
    "deal remove",
    "{what:offered}",
    help="Take something back out of the trade you are making.",
    verbs=["deal take back"],
    group="Things",
)
def deal_remove(turn: Turn) -> None:
    both = mine, _ = _need_sides(turn)
    if turn.text("what") == "money":
        mine.bargain.money = 0
    else:
        mine.bargain.items.remove(turn.text("what"))
    _changed(both)


def _changed(both: tuple[Side, Side]) -> None:
    """One side is different, so what either had agreed to no longer stands."""
    mine, theirs = both
    mine.bargain.agreed = theirs.bargain.agreed = False
    mine.bargain.changed = mine.world.tick
    for side in (both, both[::-1]):
        _show(side)


@command(
    "deal agree",
    help="Agree to the trade as it stands. Once you both have, it is done.",
    verbs=["deal accept", "agree", "shake hands"],
    group="Things",
)
def deal_agree(turn: Turn) -> None:
    mine, theirs = _need_sides(turn)
    if not mine.offer() and not theirs.offer():
        raise Refused("There is nothing in it yet.")
    if turn.world.tick - theirs.bargain.changed < A_MOMENT and theirs.bargain.changed:
        raise Refused(f"{theirs.name} has only just changed it. Look it over, then agree.")
    for one, other in ((mine, theirs), (theirs, mine)):
        if fault := one.fault(other):
            raise Refused(fault.replace(f"{mine.name} ", "You ", 1))
    mine.bargain.agreed = True
    if theirs.bargain.agreed:
        _exchange(mine, theirs)
        return
    turn.tell(f"You agree. It is up to {theirs.name} now.")
    spans = [text(f"{mine.name} agrees to the trade. "), link("Agree", "deal agree")]
    turn.world.show(theirs.who, Line("told", spans, "notice"))


def _exchange(mine: Side, theirs: Side) -> None:
    """Hand everything over, both ways at once."""
    world, money = mine.world, mine.world.game.money
    ways = [(mine, theirs, mine.items, mine.offer()), (theirs, mine, theirs.items, theirs.offer())]
    for giver, taker, items, _ in ways:
        for item in items:
            if not _inside_another(world, item, items):
                world.move(item, taker.who.id)
        if money and giver.bargain.money:
            money.give(giver.who, -giver.bargain.money)
            money.give(taker.who, giver.bargain.money)
    for giver, taker, _, offer in ways:
        words = f"{giver.name} hands you {listing(offer) or 'nothing'}."
        done = [Section("", (Row("", (text(words),)),))]
        show_sheet(world, taker.who, f"Traded with {giver.name}", done)
        giver.who.drop(Bargain)
    world.emit(Swapped(actor=mine.who.id, place=mine.who.place, target=theirs.who.id))


@command(
    "deal stop",
    help="Call off the trade you are making.",
    verbs=["deal cancel", "deal end"],
    group="Things",
)
def deal_stop(turn: Turn) -> None:
    if not _call_off(turn.world, turn.player):
        turn.tell("You aren't trading with anyone.")


def _call_off(world: World, who: Entity) -> bool:
    """End whatever trade someone was making or had asked for."""
    mine = who.drop(Bargain)
    other = world.get(mine.partner) if mine else None
    if not mine or not other:
        return False
    theirs = other.get(Bargain)
    if theirs and theirs.partner == who.id:
        other.drop(Bargain)
        world.tell(other, f"The trade with {world.name(who)} is off.", "notice")
    world.tell(who, f"The trade with {world.name(other)} is off.", "quiet")
    return True


def _walk_off(world: World, event: Moved | Left) -> None:
    if who := world.get(event.actor):
        _call_off(world, who)


def _show(both: tuple[Side, Side]) -> None:
    """Show the first of two people what each would hand over."""
    mine, theirs = both
    world = mine.world
    sections = [
        Section("You hand over", tuple(_mine(mine)), "" if mine.offer() else "Nothing yet."),
        Section(
            f"{theirs.name} hands over",
            tuple(Row("", (text(thing),)) for thing in theirs.offer()),
            "" if theirs.offer() else "Nothing yet.",
        ),
    ]
    state = f"{theirs.name} agrees. " if theirs.bargain.agreed else ""
    ways = (text(state), link("Agree", "deal agree"), text(" or "), link("stop", "deal stop"))
    show_sheet(
        world, mine.who, f"Trading with {theirs.name}", [*sections, Section("", (Row("", ways),))]
    )


def _mine(side: Side) -> Iterator[Row]:
    for item in side.items:
        back = link("Take it back", f"deal remove #{item.id}")
        yield Row(side.world.name(item).capitalize(), (back,))
    if side.bargain.money and side.world.game.money:
        words = side.world.game.money.say(side.bargain.money)
        yield Row(words.capitalize(), (link("Take it back", "deal remove money"),))


def _offers(world: World, viewer: Entity, other: Entity) -> list[str]:
    return ["deal with"] if other.kind == "player" and other is not viewer else []


def install(game: Game) -> None:
    game.add_component("bargain", Bargain)
    game.add_event(Swapped, _narrate)
    game.add_slot(OFFERED)
    for each in (deal_with, deal, deal_add, deal_remove, deal_agree, deal_stop):
        game.add_command(each)
    game.on(Moved, _walk_off)
    game.on(Left, _walk_off)
    game.add_offers(_offers)
    game.add_mechanic("trades", "Two players can trade, and both have to agree.")
