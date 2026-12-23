"""Commands for taking in what is here."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.carrying import capacity_of, load_of, measured
from engine.play.describing import grouped, look_at, pass_by, show_offers, show_room
from engine.play.finding import meet_eyes
from engine.play.movement import step
from engine.play.parsing.commands import Turn, command
from engine.play.parsing.reader import Detail
from engine.play.prose import fill
from engine.play.view import View
from engine.play.wearing import wardrobe
from engine.text import Line, join, listing, text
from engine.world.components import Attention, Explored, Trip
from engine.world.entity import Entity
from engine.world.events import Halted, Looked, Moved
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


@command(
    "look",
    "",
    "around|about",
    "{thing:thing}",
    "at {thing:thing}",
    "in|inside|into {thing:thing}",
    help="See where you are, or look closely at something.",
    verbs=["l", "examine", "x", "inspect", "study", "check", "what is", "what's", "who is", "who's",
           "where am i", "look for", "search"],
    group="Knowing",
    details="Words in a description that stand out are worth looking at. A second look at the "
    "same place at a different time can show something new.",
    examples=["look", "x me"],
)  # fmt: skip
def look(turn: Turn) -> None:
    world, thing = turn.world, turn.args.get("thing")
    if thing is None:
        show_room(world, turn.player)
    elif isinstance(thing, Detail):
        said = fill(world.context(turn.player, turn.here), thing.text)
        turn.show(Line("detail", [text(said)]))
    else:
        look_at(world, turn.player, turn.entity("thing"))


@command(
    "listen",
    "",
    "to|at {thing:thing}",
    help="Stand still and listen.",
    verbs=["hear", "listen for", "eavesdrop"],
    group="Knowing",
    details="Some places have a sound worth hearing. What people say near you reaches you without "
    "it.",
)
def listen(turn: Turn) -> None:
    world, thing = turn.world, turn.args.get("thing")
    if isinstance(thing, Detail):
        turn.tell("Nothing you can make out.")
    elif isinstance(thing, Entity):
        name = world.name(thing)
        silent = f"The {name} makes no sound." if thing.kind == "item" else ""
        turn.tell(silent or f"{name} isn't saying anything just now.")
    elif heard := [d.text for d in turn.reader.details() if "sound" in d.names]:
        turn.tell(fill(world.context(turn.player, turn.here), heard[0]))
    elif company := turn.reader.npcs():
        names = listing(world.name(p) for p in company)
        turn.tell(f"You wait for somebody to speak. {names} may have more to say if you ask.")
    else:
        turn.tell("Nothing but what you can already see the cause of.")


@command(
    "open",
    "{way:exit}",
    "{thing:thing}",
    help="Open something, or go through a door.",
    verbs=["unlock", "look inside", "look in"],
    group="Things",
)
def open_(turn: Turn) -> None:
    world, thing = turn.world, turn.args.get("thing")
    if turn.has("way"):
        turn.warn(step(world, turn.player, turn.text("way")))
    elif not isinstance(thing, Entity):
        turn.tell("You can't open that.")
    elif not world.is_container(thing):
        named = f"the {world.name(thing)}" if thing.kind == "item" else "that"
        turn.tell(f"You can't open {named}.")
        show_offers(world, turn.player, thing)
    elif world.items(thing.id):
        look_at(world, turn.player, thing)
    else:
        turn.tell(f"The {world.name(thing)} is empty.")


@command(
    "inventory",
    help="List what you are carrying.",
    verbs=["i", "inv", "what am i carrying", "carrying"],
    group="Knowing",
)
def inventory(turn: Turn) -> None:
    world, player = turn.world, turn.player
    held = [item for item in world.items(player.id) if not world.is_worn(item)]
    if on := wardrobe(world, player, player):
        turn.tell(on)
    if not held:
        turn.tell("You are carrying nothing else." if on else "You are carrying nothing.")
        return
    things = join(grouped(world, held, View(world, player)))
    most = measured(world, capacity_of(world, player))
    room = f" That comes to {load_of(world, player)} of the {most} you can carry."
    spans = [text("You are carrying "), *things, text("."), text(room)]
    world.show(player, Line("inventory", spans))


# --- As things happen -------------------------------------------------------------------------


def _attend(world: World, event: Looked) -> None:
    """Remember what was looked at last, so *it* and *them* work."""
    looker, target = world.get(event.actor), world.get(event.target)
    if looker and target and looker.kind == "player":
        key = "it" if target.kind == "item" else "person"
        looker.need(Attention).last[key] = target.id


def _halt(world: World, event: Halted) -> None:
    walker = world.get(event.actor)
    if walker:
        show_room(world, walker)


def _arrive(world: World, event: Moved) -> None:
    mover, place = world.get(event.actor), event.place or ""
    if mover is None:
        return
    if mover.kind != "player":
        for player in world.characters(place):
            if player.kind == "player" and world.can_see(player, mover):
                player.need(Explored).people[mover.id] = place
        return
    trip = mover.get(Trip)
    known = mover.need(Explored).rooms.get(place, world.tick) < world.tick
    if trip and trip.goal and known:
        pass_by(world, mover)
    else:
        show_room(world, mover)
    meet_eyes(world, mover)


def install(game: Game) -> None:
    for item in (look, listen, open_, inventory):
        game.add_command(item)
    game.on(Looked, _attend)
    game.on(Moved, _arrive)
    game.on(Halted, _halt)
