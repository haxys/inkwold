"""Taking a property, keeping it, and saying who may come in."""

from __future__ import annotations

from collections.abc import Iterator

from engine.play.groups.bank import note
from engine.play.groups.roll import MEMBER, group_of
from engine.play.mail.commands import check_can_pay
from engine.play.panels import Row
from engine.play.parsing.commands import Refused, Turn, command
from engine.play.parsing.reader import Reader
from engine.play.parsing.slots import choice_slot
from engine.play.property.deeds import (
    AHEAD,
    DAY,
    Deed,
    Property,
    days_left,
    deeds,
    held_by,
    is_let_in,
    places_of,
    properties,
    property_of,
)
from engine.play.property.keeping import PropertyChanged, clear_out, vacate
from engine.play.sheets import Section, show_sheet
from engine.text import Span, link, listing, text
from engine.world.entity import Entity
from engine.world.names import room_id
from engine.world.world import World

MOST = 3
"""How many properties one character may have."""


def _every(reader: Reader) -> dict[str, tuple[str, ...]]:
    return {id: (each.name,) for id, each in properties(reader.world).items()}


def _yours(reader: Reader) -> dict[str, tuple[str, ...]]:
    known = properties(reader.world)
    return {id: (known[id].name,) for id in held_by(reader.world, reader.player)}


PROPERTY_SLOT = choice_slot(
    "property", "somewhere that can be yours", _every, "There's nowhere to have called “{}”."
)
YOURS = choice_slot("own_property", "a property of yours", _yours, "You have nothing called “{}”.")


def terms(world: World, each: Property) -> str:
    """What a property costs: *20 marks for 30 days*."""
    price = world.game.money.say(each.price) if world.game.money and each.price else "Free"
    return f"{price} for {each.days} days" if each.days else f"{price}, for good"


@command(
    "home",
    help="See what you have for your own, and what there is to take.",
    verbs=["property", "properties", "my home", "homes"],
    group="Property",
)
def home(turn: Turn) -> None:
    world, player, mine = turn.world, turn.player, held_by(turn.world, turn.player)
    known, held = properties(world), deeds(world)
    free = {id: each for id, each in known.items() if id not in held}
    sections = [
        Section(known[id].name, tuple(_deed_rows(world, id, known[id], deed)))
        for id, deed in mine.items()
    ]
    rows = tuple(_free_row(world, player, id, each) for id, each in free.items())
    note = "" if rows else "Everything is taken just now."
    show_sheet(world, player, "Property", [*sections, Section("Free to take", rows, note)], "home")


def _deed_rows(world: World, id: str, each: Property, deed: Deed) -> Iterator[Row]:
    if deed.until:
        left = days_left(world, deed)
        more = link(f"Pay {terms(world, each)}", f"home pay #{id}")
        yield Row("Paid for", (text(f"{left} more day{'s' * (left != 1)}. "), more))
    else:
        yield Row("Paid for", (text("It is yours for good."),))
    names = [world.name(guest) for guest in deed.guests]
    names += [f"everyone in your {deed.shared}"] if deed.shared else []
    yield Row("Guests", (text(f"{listing(names) or 'Nobody'}."),))


def _free_row(world: World, player: Entity, id: str, each: Property) -> Row:
    at = room_id(each.at)
    here = player.place == at
    spans: list[Span] = [text(f"{each.summary} {terms(world, each)}. ".lstrip())]
    spans.append(link("Take it", f"home take #{id}") if here else text(f"Go to {world.name(at)}."))
    return Row(each.name, tuple(spans))


@command(
    "home take",
    "",
    "{which:property}",
    help="Take a property for your own, if it is free. Stand outside it, or beside it.",
    verbs=["home rent", "rent", "home buy"],
    group="Property",
    details="Only you and your guests can go in, or take things from a chest that is yours. When "
    "what you paid for runs out, everything you kept there is sent to you.",
)
def take(turn: Turn) -> None:
    world, player = turn.world, turn.player
    known = properties(world)
    here = [id for id, p in known.items() if room_id(p.at) == turn.here.id]
    if turn.has("which"):
        id = turn.text("which")
    elif len(free := [id for id in here if id not in deeds(world)]) == 1:
        id = free[0]
    else:
        raise Refused("Say which. “Home” shows what there is, and where.")
    each, deed = known[id], deeds(world).get(id)
    if deed:
        whose = "yours" if deed.owner == player.id else f"{world.name(deed.owner)}'s"
        raise Refused(f"{each.name} is {whose} already.")
    if id not in here:
        raise Refused(f"To take {each.name}, go to {world.name(room_id(each.at))}.")
    if len(held_by(world, player)) >= MOST:
        raise Refused(f"You have {MOST} already, which is as many as anybody may.")
    _pay(world, player, each)
    until = world.tick + world.ticks(each.days * DAY) if each.days else 0
    deeds(world)[id] = Deed(player.id, until)
    turn.tell(f"{each.name} is yours{f' for {each.days} days' if each.days else ''}.", "notice")
    world.emit(PropertyChanged(actor=player.id, place=turn.here.id, name=each.name, how="taken"))


def _pay(world: World, who: Entity, each: Property) -> None:
    if each.price and world.game.money:
        check_can_pay(world, who, each.price)
        world.game.money.give(who, -each.price)


def _pay_from_bank(turn: Turn, each: Property, deed: Deed) -> None:
    """Pay with what a group keeps together, if this is shared with it."""
    world, player, kind = turn.world, turn.player, turn.text("kind").lower()
    owner = world.get(deed.owner)
    group = group_of(world, owner, kind) if owner else None
    if group is None or deed.shared != kind or player.id not in group.ranks:
        raise Refused(f"{each.name} isn't shared with a {kind} of yours.")
    if group.ranks[player.id] == MEMBER:
        raise Refused("That is for its leader and officers to do.")
    if money := world.game.money:
        if group.money < each.price:
            raise Refused(f"There is only {money.say(group.money)} in the bank.")
        group.money -= each.price
        note(world, group, player, f"paid {money.say(each.price)} for {each.name}")


def _one(turn: Turn, guests: bool = False) -> tuple[str, Property, Deed]:
    """The property someone means: the one they name, or are at, or their only one."""
    world, player, held = turn.world, turn.player, deeds(turn.world)
    if turn.has("which"):
        ids = [turn.text("which")]
    else:
        chests = [property_of(world, item) for item in turn.reader.loose()]
        near = [found[0] for found in (property_of(world, turn.here), *chests) if found]
        ids = [id for id in near if is_let_in(world, held.get(id), player)]
        ids = ids or list(held_by(world, player))
    if not ids:
        raise Refused("You have nowhere of your own. “Home” shows what there is.")
    if len(ids) > 1:
        names = listing(properties(world)[id].name for id in ids)
        raise Refused(f"Say which you mean: {names}.")
    deed = held.get(ids[0])
    if deed is None or not (guests or deed.owner == player.id):
        raise Refused("That isn't yours.")
    return ids[0], properties(world)[ids[0]], deed


@command(
    "home pay",
    "",
    "{which:property}",
    "from {kind:word}",
    "{which:property} from {kind:word}",
    help="Pay for another term. A guest can pay as well.",
    verbs=["pay rent", "home renew"],
    group="Property",
    details="If it is shared with a lasting group that has a bank, its leader and officers can pay "
    "from that: say “from” and what kind of group it is.",
)
def pay(turn: Turn) -> None:
    world, (_, each, deed) = turn.world, _one(turn, guests=True)
    if not is_let_in(world, deed, turn.player):
        raise Refused("That isn't yours.")
    if not deed.until:
        raise Refused(f"{each.name} is paid for, for good.")
    term = world.ticks(each.days * DAY)
    if not each.days or deed.until + term > world.tick + AHEAD * term:
        raise Refused(f"It is paid for {days_left(world, deed)} days, which is far enough ahead.")
    if turn.has("kind"):
        _pay_from_bank(turn, each, deed)
    else:
        _pay(world, turn.player, each)
    deed.until, deed.warned = deed.until + term, False
    turn.tell(f"{each.name} is paid for, for another {days_left(world, deed)} days.")


@command(
    "home invite",
    "{who:player}",
    "{who:player} to {which:own_property}",
    help="Let another player come and go in a property of yours.",
    verbs=["home let in"],
    group="Property",
    details="A guest can take what is kept there, so choose with care.",
)
def invite(turn: Turn) -> None:
    world, who, (_, each, deed) = turn.world, turn.entity("who"), _one(turn)
    if who.id in deed.guests:
        raise Refused(f"{world.name(who)} is a guest there already.")
    deed.guests.append(who.id)
    turn.tell(f"{world.name(who)} may come and go in {each.name} now.")
    world.tell(who, f"{world.name(turn.player)} lets you into {each.name}.", "notice")


@command(
    "home remove",
    "{who:player}",
    "{who:player} from {which:own_property}",
    help="Stop someone from coming into a property of yours.",
    verbs=["home uninvite", "home keep out"],
    group="Property",
)
def remove(turn: Turn) -> None:
    world, who, (_, each, deed) = turn.world, turn.entity("who"), _one(turn)
    if who.id not in deed.guests:
        raise Refused(f"{world.name(who)} isn't a guest there.")
    deed.guests.remove(who.id)
    turn.tell(f"{world.name(who)} can't come into {each.name} any more.")
    _see_out(world, each, deed)


def _see_out(world: World, each: Property, deed: Deed) -> None:
    """Put anyone outside who is in a property and may no longer be."""
    for place in places_of(world, each):
        for who in world.inside(place.id):
            if who.kind == "player" and not is_let_in(world, deed, who):
                clear_out(world, who, each)


@command(
    "home share",
    "",
    "with {kind:word}",
    "{kind:word}",
    help="Let everyone in a lasting group of yours into a property. Say it again to stop.",
    group="Property",
)
def share(turn: Turn) -> None:
    world, (_, each, deed) = turn.world, _one(turn)
    kinds = [kind.name for kind in world.game.rules.groups.values() if kind.lasting]
    wanted = turn.text("kind").lower() if turn.has("kind") else "".join(kinds[:1])
    if wanted not in kinds:
        raise Refused(f"You can share it with your {listing(kinds) or 'guests only'}.")
    deed.shared = "" if deed.shared == wanted else wanted
    if deed.shared:
        turn.tell(f"Everyone in your {wanted} may come and go in {each.name} now.")
    else:
        turn.tell(f"{each.name} is open only to you and your guests now.")
        _see_out(world, each, deed)


@command(
    "home give up",
    "{which:own_property}",
    help="Give up a property. Whatever is kept there is sent to you.",
    verbs=["home leave"],
    group="Property",
)
def give_up(turn: Turn) -> None:
    id, each, _ = _one(turn)
    vacate(turn.world, id, f"This is what you kept in {each.name}.")
    turn.tell(f"{each.name} is no longer yours.")
