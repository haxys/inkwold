"""Handling things: taking, dropping, giving, containers and reading."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.carrying import has_on_them, leaning_on, room_for, too_much
from engine.play.dialogue import offer
from engine.play.minds import shift_regard
from engine.play.parsing.commands import Refused, Turn, command
from engine.play.prose import read_out
from engine.world import events as ev
from engine.world.components import Memory
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

A_WHILE = 720
"""How many minutes pass before a second gift warms someone as much as the first."""


def pick_up(world: World, actor: Entity, item: Entity) -> str | None:
    """Take something. Returns why not, or None when it is done."""
    definition = world.item(item)
    if definition is None or definition.fixed:
        return f"{world.name(item).capitalize()} won't move."
    reason = world.game.refusal("take", world, actor, item)
    if reason:
        return reason
    if not has_on_them(world, actor, item) and not room_for(world, actor, item):
        return too_much(world, actor, item)
    source, place = item.place or "", world.where_id(actor)
    world.move(item, actor.id)
    world.emit(ev.Taken(actor=actor.id, item=item.id, source=source, place=place))
    return None


def put_down(world: World, actor: Entity, item: Entity, into: Entity | None = None) -> str | None:
    """Put something down, or into something. Returns why not, or None when it is done."""
    place = world.where(actor)
    if place is None:
        return "There's nowhere to put it."
    reason = world.game.refusal("drop", world, actor, item, into.id if into else "")
    if reason:
        return reason
    if into is item or (into and has_on_them(world, item, into)):
        return "It won't fit inside itself."
    kept = into is not None and has_on_them(world, actor, into)
    if item.place == actor.id and (reason := leaning_on(world, actor, item, kept)):
        return reason
    world.move(item, into.id if into else place.id)
    world.emit(
        ev.Dropped(actor=actor.id, item=item.id, into=into.id if into else "", place=place.id)
    )
    return None


# --- Commands ---------------------------------------------------------------------------------


@command(
    "take",
    "all|everything",
    "all|every|both {all:lying}",
    "{item:lying}",
    "{item:lying} from {source:container}",
    "{item:lying} up",
    help="Pick something up.",
    verbs=["get", "grab", "pick up", "pick", "collect", "gather"],
    group="Things",
    details="“take all” picks up everything loose here, and “take all” with a name every one of "
    "those. You can only carry so much, "
    "and “inventory” shows how much you have.",
    examples=["take all"],
)
def take(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if turn.has("item"):
        item = turn.entity("item")
        if turn.has("source"):
            item = _same_from(world, item, turn.entity("source"))
        turn.warn(pick_up(world, player, item))
        return
    loose = [i for i in turn.reader.loose() if (d := world.item(i)) and not d.fixed]
    if turn.has("all"):
        alike = turn.entity("all")
        loose = [i for i in loose if i.proto == alike.proto] or [alike]
    if not loose:
        turn.tell("There's nothing loose here.")
    for item in loose:
        if reason := pick_up(world, player, item):
            turn.warn(reason)
            break


def _same_from(world: World, item: Entity, source: Entity) -> Entity:
    """Whatever goes by that name in a container, when there may be others lying about."""
    if item.place == source.id:
        return item
    alike = [e for e in world.items(source.id) if world.name(e) == world.name(item)]
    if not alike:
        raise Refused(f"There's no {world.name(item)} in the {world.name(source)}.")
    return alike[0]


@command(
    "drop",
    "all|everything",
    "all|every|both {all:held}",
    "{item:held}",
    "{item:held} in|into|on {into:container}",
    "{item:held} down",
    help="Put something down, or into something.",
    verbs=["put down", "put", "leave", "place", "discard"],
    group="Things",
)
def drop(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if turn.has("item"):
        into = turn.entity("into") if turn.has("into") else None
        turn.warn(put_down(world, player, turn.entity("item"), into))
        return
    held = world.items(player.id)
    if not held:
        turn.tell("You aren't carrying anything.")
    if turn.has("all"):
        held = [i for i in held if i.proto == turn.entity("all").proto]
    held = [i for i in held if not world.is_worn(i)] or held
    held.sort(key=lambda i: bool((d := world.item(i)) and d.capacity))  # Bags last.
    for reason in [put_down(world, player, item) for item in held]:
        turn.warn(reason)


@command(
    "give",
    "{item:held} to {who:character}",
    "{who:character} {item:held}",
    help="Give something to someone here.",
    verbs=["hand", "offer", "pass"],
    group="Things",
    details="People notice what they are given, and remember. If someone has been asking for it, "
    "this is the same as handing it over in conversation.",
)
def give(turn: Turn) -> None:
    world, player = turn.world, turn.player
    item, who = turn.entity("item"), turn.entity("who")
    if who.kind == "npc" and (
        any(taker(world, player, who, item) for taker in world.game.takers)
        or offer(world, player, who, item)
    ):
        return
    person = world.person(who)
    if person and person.many and not person.dialogue:
        turn.tell(f"The {world.name(who)} has no use for it.")
        return
    reason = world.game.refusal("give", world, player, item, who.id)
    reason = reason or leaning_on(world, player, item)
    if not reason and who.kind == "player" and not room_for(world, who, item):
        reason = f"{world.name(who)} can't carry any more."
    if reason:
        turn.warn(reason)
        return
    world.move(item, who.id)
    world.emit(ev.Given(actor=player.id, item=item.id, receiver=who.id, place=turn.here.id))


@command(
    "read",
    "{thing:thing}",
    help="Read something with writing on it.",
    group="Things",
)
def read_thing(turn: Turn) -> None:
    world, thing = turn.world, turn.args["thing"]
    if not isinstance(thing, Entity):
        turn.tell(thing.text)
        return
    definition = world.item(thing)
    words = read_out(world.context(turn.player, thing), definition.text) if definition else ""
    if words:
        turn.tell(words, "story")
        world.emit(ev.Looked(actor=turn.player.id, target=thing.id, place=turn.here.id))
    else:
        turn.tell("There's nothing written there.")


def _please(world: World, event: ev.Given) -> None:
    """An NPC given something keeps it, and thinks a little better of the giver."""
    receiver, giver = world.get(event.receiver), world.get(event.actor)
    if receiver and giver and receiver.kind == "npc" and giver.kind == "player":
        lately = any(
            claim.act == "gave"
            and claim.subject == giver.id
            and world.minutes_since(claim.tick) < A_WHILE
            for claim in receiver.need(Memory).claims.values()
        )
        shift_regard(world, receiver, giver, 1 if lately else 4)


def install(game: Game) -> None:
    for item in (take, drop, give, read_thing):
        game.add_command(item)
    game.on(ev.Given, _please)
