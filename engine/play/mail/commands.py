"""Writing to people, and reading what they wrote."""

from __future__ import annotations

from collections.abc import Sequence

from engine.play.carrying import leaning_on, room_for
from engine.play.mail.box import MOST, Letter, contents, holds_anything, letters_of, send_letter
from engine.play.mail.events import Posted
from engine.play.panels import Row
from engine.play.parsing.commands import Refused, Turn, command
from engine.play.parsing.nouns import Found, Match, match_entity
from engine.play.parsing.reader import Reader
from engine.play.parsing.slots import Slot
from engine.play.parsing.words import Word, quoted
from engine.play.sheets import Section, show_sheet
from engine.play.social import check_may_speak
from engine.text import Line, link, listing, speech, text
from engine.world.entity import Entity
from engine.world.names import player_id
from engine.world.world import World

MAX_WORDS = 1000
UNREAD = 5
"""How many letters someone can have waiting from one person before they have read any."""


def _player(reader: Reader, query: Sequence[Word]) -> Match:
    """Someone by their whole name, away or not, or a connected player by part of it."""
    others = [p for p in reader.world.players() if p is not reader.player]
    if len(query) == 1:
        known = reader.world.get(player_id(query[0].low))
        if known and known is not reader.player:
            return Found(known)
    missing = (
        f"There's nobody called “{quoted(query)}”. Type the whole name of someone who is away."
    )
    return match_entity(reader, query, others, missing)


PLAYER = Slot(
    "player",
    "any other player, awake or not",
    _player,
    lambda r: [r.world.name(p) for p in r.world.players() if p is not r.player],
    gives="entity",
)


def _check_office(turn: Turn) -> None:
    """Stop here, and say so, unless parcels are dealt with where they are."""
    tag, room = turn.world.game.mail_at, turn.world.place(turn.here)
    if tag and not (room and tag in room.tags):
        raise Refused("Parcels are sent and collected at a post office. There isn't one here.")


def _check_box(turn: Turn, to: Entity) -> None:
    check_may_speak(turn)
    waiting, sender = letters_of(to), turn.world.name(turn.player)
    name = turn.world.name(to)
    if len(waiting) >= MOST:
        raise Refused(f"There is no room left in {name}'s mailbox.")
    if len([one for one in waiting if one.sender == sender and not one.read]) >= UNREAD:
        raise Refused(f"{name} has {UNREAD} letters from you still to read.")


@command(
    "mail",
    help="See what letters and parcels you have.",
    verbs=["letters", "mailbox", "my mail", "check mail"],
    group="People",
)
def mail(turn: Turn) -> None:
    world, letters = turn.world, letters_of(turn.player)
    rows = tuple(_row(world, number, one) for number, one in enumerate(letters, 1))[::-1]
    note = "" if letters else "You have no letters."
    show_sheet(world, turn.player, "Your mail", [Section("", rows, note)], "mail")


def _row(world: World, number: int, letter: Letter) -> Row:
    notes = [] if letter.read else ["new"]
    if holds_anything(world, letter):
        notes.append("something in it")
    about = f" ({', '.join(notes)})" if notes else ""
    start = letter.words if len(letter.words) <= 40 else letter.words[:40].rstrip() + "…"
    words = text(f"{start}{about} ")
    return Row(f"{number}. {letter.sender}", (words, link("Read", f"mail read {number}")))


def _letter(turn: Turn) -> tuple[int, Letter]:
    number, letters = turn.number("number"), letters_of(turn.player)
    if not 1 <= number <= len(letters):
        have = f"You have {len(letters)}." if letters else "You have none."
        raise Refused(f"There is no letter {number}. {have}")
    return number, letters[number - 1]


@command(
    "mail read",
    "",
    "{number:number}",
    help="Read a letter. Without a number, the oldest you haven't read.",
    verbs=["read letter", "read mail", "open letter", "open parcel"],
    group="People",
)
def read_letter(turn: Turn) -> None:
    world = turn.world
    if turn.has("number"):
        number, letter = _letter(turn)
    else:
        unread = [(n, one) for n, one in enumerate(letters_of(turn.player), 1) if not one.read]
        if not unread:
            raise Refused("You have read everything there is.")
        number, letter = unread[0]
    letter.read = True
    turn.show(Line("mail", [text(f"{letter.sender} writes: "), speech(letter.words)], "story"))
    if holds_anything(world, letter):
        inside = _inside(world, letter)
        spans = [text(f"With it: {inside}. "), link("Collect it", f"mail collect {number}")]
    else:
        spans = [link("Throw it away", f"mail discard {number}")]
    turn.show(Line("told", spans))


def _inside(world: World, letter: Letter) -> str:
    things = [world.label(item) for item in contents(world, letter)]
    if letter.money and world.game.money:
        things.append(world.game.money.say(letter.money))
    return listing(things)


@command(
    "mail write",
    "{who:player} {words:words}",
    "to {who:player} {words:words}",
    help="Write to another player, who can read it whenever they are next here.",
    verbs=["write to", "write", "letter to", "mail to", "send letter to"],
    group="People",
    examples=["mail write Ada Meet me by the gate."],
)
def write(turn: Turn) -> None:
    to = turn.entity("who")
    _check_box(turn, to)
    send_letter(turn.world, to, turn.world.name(turn.player), turn.text("words")[:MAX_WORDS])
    turn.tell(f"You write to {turn.world.name(to)}.")


@command(
    "mail send",
    "{item:held} to {who:player}",
    "{sum:sum} to {who:player}",
    help="Send something you carry to another player, awake or not.",
    verbs=["send", "post", "mail parcel"],
    group="People",
    details="It waits for them until they collect it.",
)
def send(turn: Turn) -> None:
    world, player, to = turn.world, turn.player, turn.entity("who")
    _check_office(turn)
    _check_box(turn, to)
    sender, name = world.name(player), world.name(to)
    if turn.has("sum"):
        amount = turn.number("sum")
        said = check_can_pay(world, player, amount)
        if world.game.money:
            world.game.money.give(player, -amount)
        send_letter(world, to, sender, "This is for you.", money=amount)
    else:
        item = turn.entity("item")
        refused = world.game.refusal("give", world, player, item, to.id)
        if reason := refused or leaning_on(world, player, item):
            raise Refused(reason)
        said = f"the {world.name(item)}" if world.is_common(item) else world.name(item)
        send_letter(world, to, sender, "This is for you.", [item])
    turn.tell(f"You send {said} to {name}.")
    world.emit(Posted(actor=player.id, place=turn.here.id, receiver=to.id))


def check_can_pay(world: World, who: Entity, amount: int) -> str:
    """Stop here, and say so, if someone doesn't have an amount. Returns how to say it."""
    money = world.game.money
    if money is None or amount < 1:
        raise Refused("Say how much.")
    if money.has(who) < amount:
        raise Refused(f"You have only {money.say(money.has(who))}.")
    return money.say(amount)


@command(
    "mail collect",
    "",
    "{number:number}",
    help="Take what came with your letters.",
    verbs=["collect mail", "collect parcels", "collect parcel", "take parcel"],
    group="People",
)
def collect(turn: Turn) -> None:
    world, player = turn.world, turn.player
    letters = [_letter(turn)[1]] if turn.has("number") else letters_of(player)
    full = [letter for letter in letters if holds_anything(world, letter)]
    if not full:
        raise Refused("There is nothing to collect.")
    _check_office(turn)
    taken: list[str] = []
    left = False
    for letter in full:
        letter.read = True
        if letter.money and world.game.money:
            world.game.money.give(player, letter.money)
            taken.append(world.game.money.say(letter.money))
            letter.money = 0
        for item in contents(world, letter):
            if room_for(world, player, item):
                taken.append(world.label(item))
                world.move(item, player.id)
            else:
                left = True
    if taken:
        turn.tell(f"You collect {listing(taken)}.")
    if left:
        turn.tell("You can't carry the rest. It will be kept for you.", "warning")


@command(
    "mail discard",
    "{number:number}",
    "all",
    help="Throw away a letter, or all that you have read. Anything with something in it is kept.",
    verbs=["mail delete", "discard letter", "throw away letter"],
    group="People",
)
def discard(turn: Turn) -> None:
    world, letters = turn.world, letters_of(turn.player)
    if turn.has("number"):
        number, letter = _letter(turn)
        if holds_anything(world, letter):
            raise Refused(f"There is still something in it: {_inside(world, letter)}.")
        del letters[number - 1]
        turn.tell("You throw it away.")
        return
    kept = [one for one in letters if not one.read or holds_anything(world, one)]
    turn.tell(f"You throw away {len(letters) - len(kept)} and keep {len(kept)}.")
    letters[:] = kept
