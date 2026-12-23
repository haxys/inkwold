"""Putting things on and taking them off, for games whose characters have somewhere to put them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.carrying import capacity_of, load_of
from engine.play.parsing.commands import Turn, command
from engine.text import listing
from engine.world.components import Wearing
from engine.world.entity import Entity
from engine.world.events import PutOn, TookOff
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


def in_hand(world: World, item: Entity) -> bool:
    """Whether something is held to be used, and not worn like clothes."""
    definition, places = world.item(item), world.game.rules.places
    return bool(definition and definition.wear and all(map(places.get, definition.wear)))


def put_on(world: World, who: Entity, item: Entity) -> str | None:
    """Put something on, and take off what is in its way. Returns why not, or None when done."""
    definition = world.item(item)
    if definition is None or not definition.wear:
        return f"The {world.name(item)} isn't something to put on."
    if world.is_worn(item):
        return f"You already have the {world.name(item)} {_there(world, item)}."
    if reason := world.game.refusal("wear", world, who, item):
        return reason
    for place in definition.wear:
        other = world.worn(who).get(place)
        if other and (reason := take_off(world, who, other)):
            return reason
    who.need(Wearing).places.update(dict.fromkeys(definition.wear, item.id))
    room = world.where(who)
    world.emit(
        PutOn(
            actor=who.id,
            item=item.id,
            place=room.id if room else None,
            held=in_hand(world, item),
        )
    )
    return None


def take_off(world: World, who: Entity, item: Entity) -> str | None:
    """Take something off and keep hold of it. Returns why not, or None when it is done."""
    if not world.is_worn(item):
        return f"You don't have the {world.name(item)} {_there(world, item)}."
    places = who.need(Wearing).places
    kept = dict(places)
    for place in [p for p, id in places.items() if id == item.id]:
        del places[place]
    if load_of(world, who) > capacity_of(world, who):
        places.clear()
        places.update(kept)
        name = world.name(item)
        there = _there(world, item)
        return f"You couldn't carry the rest without the {name} {there}. Put something down first."
    room = world.where(who)
    world.emit(
        TookOff(
            actor=who.id,
            item=item.id,
            place=room.id if room else None,
            held=in_hand(world, item),
        )
    )
    return None


def keep_on(world: World, actor: Entity, item: Entity | None, way: str) -> str | None:
    """A guard: what someone has on has to come off before it goes anywhere."""
    if item and item.place == actor.id and world.is_worn(item):
        how = "Put it away" if in_hand(world, item) else "Take it off"
        return f"You have the {world.name(item)} {_there(world, item)}. {how} first."
    return None


def _there(world: World, item: Entity) -> str:
    return "in your hands" if in_hand(world, item) else "on"


@command(
    "wear",
    "{item:held}",
    help="Put something on, or take it in your hands to use.",
    verbs=["put on", "don", "wield", "hold", "equip"],
    group="Things",
    details="Whatever was there comes off, and you keep hold of it. “Inventory” shows what "
    "you have on.",
)
def wear(turn: Turn) -> None:
    reason = put_on(turn.world, turn.player, turn.entity("item"))
    if reason:
        turn.tell(reason, "warning")


@command(
    "remove",
    "{item:held}",
    help="Take off something you have on, or put away what is in your hands.",
    verbs=["take off", "doff", "unequip", "put away"],
    group="Things",
)
def remove(turn: Turn) -> None:
    world, item = turn.world, turn.entity("item")
    # The parser may have settled on a spare of the same kind.
    alike = [e for e in world.worn(turn.player).values() if e.proto == item.proto]
    reason = take_off(world, turn.player, alike[0] if alike else item)
    if reason:
        turn.tell(reason, "warning")


def wardrobe(world: World, viewer: Entity, who: Entity) -> str:
    """What someone looking at a character sees them wearing."""
    things = {e.id: e for e in world.worn(who).values()}.values()
    said = world.pronouns(who)
    subject = "You" if viewer is who else said.subject.capitalize()
    many = viewer is who or said.plural
    on = [world.label(e) for e in things if not in_hand(world, e)]
    held = [world.label(e) for e in things if in_hand(world, e)]
    words = []
    if on:
        words.append(f"{subject} {'have' if many else 'has'} on {listing(on)}.")
    if held:
        words.append(f"{subject} {'are' if many else 'is'} holding {listing(held)}.")
    return " ".join(words)


def install(game: Game) -> None:
    """Called by ``Game.allow_wearing``, so that games without clothes have no words for them."""
    game.add_command(wear)
    game.add_command(remove)
    game.add_guard("drop", keep_on)
    game.add_guard("give", keep_on)
    game.add_describer(wardrobe)
    game.add_mechanic("wearing", "Things to put on, which may lend you something while you do.")
