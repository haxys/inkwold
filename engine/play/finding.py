"""Commands for knowing where things are, and when it is."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from engine.content.definitions import Area
from engine.play.describing import show_room, ways_out
from engine.play.movement import closed
from engine.play.parsing.commands import Turn, command
from engine.play.parsing.nouns import Found, Unsure, find_exit, match_entity
from engine.play.parsing.words import Word
from engine.play.parsing.words import split as split_words
from engine.play.prose import remarks
from engine.play.routes import next_way
from engine.text import Line, Span, join, link, strong, text
from engine.world.components import Explored
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


@command("exits", help="List the ways out of here.", verbs=["ways", "directions"], group="Moving")
def exits(turn: Turn) -> None:
    world, room = turn.world, turn.world.place(turn.here)
    ways = turn.reader.ways()
    if not ways:
        turn.tell("There is no obvious way out.")
    for way, ref in ways.items():
        target = world.room(ref)
        label = room.exits[way].label if room else ""
        known = world.name(target) if target else "somewhere"
        spans = [link(way, f"go {way}"), text(f" — {label or known}")]
        if closed(world, turn.player, way):
            spans.append(text(", closed just now"))
        turn.show(Line("exit", spans))


@command(
    "map",
    help="List the places you know, and how to get back to them.",
    verbs=["places", "i'm lost", "i am lost", "im lost", "lost", "help i'm lost"],
    group="Moving",
    details="Choose one to walk there. In a browser the map itself is drawn beside the text.",
)
def map_(turn: Turn) -> None:
    world, player = turn.world, turn.player
    turn.tell(f"You are at {world.name(turn.here)}.")
    areas: dict[str, list[list[Span]]] = {}
    for room in turn.reader.explored():
        definition = world.place(room)
        if definition and room is not turn.here:
            area = world.content.find(Area, definition.area)
            name, place = area.name if area else definition.area, world.name(room)
            areas.setdefault(name, []).append([_walk_to(place)])
    for name, places in areas.items():
        world.show(player, Line("places", [strong(f"{name}: "), *join(places), text(".")]))
    if ways := ways_out(world, player):
        world.show(player, Line("exits", ways, "quiet"))


def meet_eyes(world: World, player: Entity) -> None:
    """Remember who was here, so that someone can be looked for later."""
    seen = player.need(Explored).people
    for person in world.around(player):
        if person.kind == "npc" and world.can_see(player, person):
            seen[person.id] = player.place or ""


@command(
    "where",
    "{words:words}",
    "",
    help="Recall where someone or something is.",
    verbs=["where is", "where's", "where are", "where can i find", "where do i find",
           "where do i get", "where would i find", "how do i find", "find", "locate",
           "how do i get to", "way to", "directions to"],
    group="Knowing",
    details="You remember where you last saw people, and every place you have been. They may have "
    "moved since.",
    examples=["where is {npc}"],
)  # fmt: skip
def where(turn: Turn) -> None:
    if not turn.has("words"):
        show_room(turn.world, turn.player)
        return
    query = split_words(turn.text("words"))
    world, near, explored = turn.world, turn.reader.reachable(), turn.player.need(Explored)
    known = [e for id in (*explored.people, *explored.rooms) if (e := world.get(id))]
    match = match_entity(turn.reader, query, [*near, *(e for e in known if e not in near)], "")
    if isinstance(match, Unsure):
        choices = join(([link(label, f"where is {pick}")] for label, pick in match.options), "or")
        spans = [text("Do you mean "), *choices, text("?")]
        turn.show(Line("told", spans))
    elif not isinstance(match, Found):
        _where_way(turn, query)
    elif match.value in near:
        turn.tell(_at_hand(world, turn.player, match.value))
    else:
        _direct(turn, match.value)


def _where_way(turn: Turn, query: Sequence[Word]) -> None:
    """What was asked for is nobody and nowhere they know, but it may be a way out."""
    way = find_exit(turn.reader, query)
    if isinstance(way, Found):
        spans = [text("That's "), link(way.value, f"go {way.value}"), text(" from here.")]
        turn.show(Line("told", spans))
        return
    said = turn.text("words").strip(" ?.!")
    turn.tell(f"You haven't come across “{said}” yet. Try asking someone.")


def _at_hand(world: World, player: Entity, found: Entity) -> str:
    if found.place == player.id:
        return "You have it with you."
    name = world.name(found) if found.kind != "item" else f"The {world.name(found)}"
    return f"{name} is right here."


def _direct(turn: Turn, found: Entity) -> None:
    """Say where someone was seen, or where a room is, and which way that is."""
    world, player = turn.world, turn.player
    room: Entity | None = found
    seen = ""
    if found.kind != "room":
        room = world.get(player.need(Explored).people[found.id])
        seen = f"You last saw {world.name(found)} at "
    if room is None or room.id == player.place:
        turn.tell(f"{seen}this very spot." if seen else "You're there now.")
        return
    spans = [text(seen), _walk_to(world.name(room))]
    if way := next_way(world, player.place or "", room.id, player):
        spans.append(text(". From here, start by going " if seen else ": start by going "))
        spans.append(link(way, f"go {way}"))
    world.show(player, Line("told", [*spans, text(".")]))


def _walk_to(place: str) -> Span:
    return link(place, f"travel to {place}")


@command(
    "time", help="Tell the time and the day.", verbs=["what time is it", "clock"], group="Knowing"
)
def time(turn: Turn) -> None:
    world = turn.world
    also = remarks(world, world.game.almanac, turn.player)
    turn.tell(" ".join([f"It is {world.clock} on day {world.day}.", *also]))


def install(game: Game) -> None:
    for item in (exits, map_, where, time):
        game.add_command(item)
