"""How rooms, people and things look to whoever is there."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence

from engine.content.definitions import Item, Npc
from engine.play.carrying import bulk_of, measured
from engine.play.movement import closed
from engine.play.parsing.reader import Detail, Reader
from engine.play.prose import read_out, remarks
from engine.play.routines import doing, presence
from engine.play.view import View
from engine.text import Line, Span, capitalise, cue, join, link, mention, pluralise, strong, text
from engine.world.components import Unique
from engine.world.entity import Entity
from engine.world.events import Looked
from engine.world.world import World

# --- Several alike ----------------------------------------------------------------------------


def plural_of(world: World, entity: Entity) -> str:
    """What several of an item, or of a kind of creature, are called."""
    definition = world.item(entity) or world.person(entity)
    return (definition.plural if definition else "") or pluralise(world.name(entity))


def grouped(world: World, items: Sequence[Entity], view: View) -> list[list[Span]]:
    """Items as spans, with identical ones counted."""
    kinds: dict[tuple[str | None, str], list[Entity]] = {}
    for item in items:
        kinds.setdefault((item.proto, world.name(item)), []).append(item)
    return [
        view.ref(same[0], "a") if len(same) == 1 else _counted(world, same)
        for same in kinds.values()
    ]


def _counted(world: World, same: Sequence[Entity]) -> list[Span]:
    first = same[0]
    return [text(f"{len(same)} "), mention(plural_of(world, first), first.id, first.kind)]


def company(world: World, view: View, people: Sequence[Entity]) -> Iterator[list[Span]]:
    """A sentence about each person here, or about several who can't be told apart."""
    groups: dict[str, list[Entity]] = {}
    for person in people:
        idle = world.is_common(person) and presence(world, person) == "is here"
        key = f"{person.proto} {world.name(person)}" if idle else person.id
        groups.setdefault(key, []).append(person)
    for alike in groups.values():
        if len(alike) == 1:
            seen = capitalise(view.ref(alike[0], "a"))
            yield [*seen, text(f" {presence(world, alike[0])}.")]
        else:
            yield [*_counted(world, alike), text(" are here.")]


# --- Rooms ------------------------------------------------------------------------------------


def with_cues(words: str, details: Sequence[Detail]) -> list[Span]:
    """Turn mentions of a room's details into things a client can make clickable."""
    names = {name.lower() for detail in details for name in detail.names if len(name) > 2}
    if not names:
        return [text(words)]
    pattern = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    spans: list[Span] = []
    end, used = 0, set[str]()
    for match in re.finditer(rf"\b({pattern})\b", words, re.I):
        name = match[0].lower()
        if name in used:
            continue
        used.add(name)
        spans += [text(words[end : match.start()]), cue(match[0], f"look {name}")]
        end = match.end()
    return [s for s in [*spans, text(words[end:])] if s["v"]]


def describe_room(world: World, viewer: Entity, room: Entity) -> str:
    definition = world.place(room)
    if definition is None:
        return "There is nothing here yet."
    words = [read_out(world.context(viewer, room), definition.description)]
    words += remarks(world, world.game.describers, viewer, room)
    return " ".join(w for w in words if w)


def exit_spans(world: World, viewer: Entity, way: str) -> list[Span]:
    """An exit to choose, and what there is to know about it."""
    definition = world.place(world.here(viewer))
    exit = definition.exits.get(way) if definition else None
    notes = [exit.label] if exit and exit.label else []
    if closed(world, viewer, way):
        notes.append("closed just now")
    return [link(way, f"go {way}"), *([text(f" ({', '.join(notes)})")] if notes else [])]


def ways_out(world: World, viewer: Entity) -> list[Span]:
    """Every exit in a sentence, or nothing if there is none."""
    ways = join(exit_spans(world, viewer, way) for way in Reader(world, viewer).ways())
    return [text("Ways out: "), *ways, text(".")] if ways else []


def show_room(world: World, viewer: Entity, brief: bool = False) -> None:
    """Describe where someone is, as if they had just walked in."""
    room = world.where(viewer)
    if room is None:
        return
    reader, view = Reader(world, viewer), View(world, viewer)
    world.show(viewer, Line("room", [strong(world.name(room))], "place", {"id": room.id}))
    if not brief:
        words = describe_room(world, viewer, room)
        world.show(viewer, Line("scene", with_cues(words, reader.details())))
    for sentence in company(world, view, reader.people()):
        world.show(viewer, Line("person", sentence, "quiet"))
    if items := reader.loose():
        spans = capitalise(join(grouped(world, items, view)))
        verb = "is" if len(items) == 1 else "are"
        world.show(viewer, Line("items", [*spans, text(f" {verb} here.")], "quiet"))
    ways = ways_out(world, viewer) or [text("There is no obvious way out.")]
    world.show(viewer, Line("exits", ways, "quiet"))


def pass_by(world: World, walker: Entity) -> None:
    """Name a familiar place on the way to another, and whoever is in it."""
    room = world.where(walker)
    if room is None:
        return
    spans = [strong(world.name(room)), text(".")]
    people = Reader(world, walker).people()
    for sentence in company(world, View(world, walker), people):
        spans += [text(" "), *sentence]
    world.show(walker, Line("passing", spans, "quiet", {"id": room.id}))


# --- People and things ------------------------------------------------------------------------


def look_at(world: World, viewer: Entity, thing: Entity) -> None:
    """Show someone everything there is to see about a person or a thing."""
    world.show(viewer, Line("detail", [text(_appearance(world, viewer, thing))]))
    person, item = world.person(thing), world.item(thing)
    if person:
        _show_person(world, viewer, thing, person)
    if item:
        _show_item(world, viewer, thing, item)
    show_offers(world, viewer, thing)
    world.emit(Looked(actor=viewer.id, target=thing.id, place=world.where_id(viewer)))


def _appearance(world: World, viewer: Entity, thing: Entity) -> str:
    definition = world.item(thing) or world.person(thing) or world.place(thing)
    if thing.kind == "player":
        default = f"{world.name(thing)} has not decided how to look yet."
        words = str(thing.vars.get("description", default))
    else:
        prose = definition.description if definition else ()
        words = read_out(world.context(viewer, thing), prose)
    own = thing.get(Unique)
    extra = [own.note] if own and own.note else []
    extra += remarks(world, world.game.describers, viewer, thing)
    return " ".join([words or "Nothing special.", *extra])


def _show_person(world: World, viewer: Entity, thing: Entity, person: Npc) -> None:
    if activity := doing(world, thing):
        they = world.pronouns(thing)
        words = f"{they.subject.capitalize()} {'are' if they.plural else 'is'} {activity}."
        world.show(viewer, Line("detail", [text(words)], "quiet"))
    ways = ["talk to"] if person.dialogue else []
    ways += [verb for offer in world.game.offers for verb in offer(world, viewer, thing)]
    if ways:
        links = join(([link(v.removesuffix(" to"), f"{v} #{thing.id}")] for v in ways), "or")
        world.show(viewer, Line("detail", [text("You could "), *links, text(".")]))


def _show_item(world: World, viewer: Entity, thing: Entity, item: Item) -> None:
    if not item.fixed and world.game.settings.capacity_unit:
        amount = bulk_of(world, thing)
        weight = f"About {measured(world, amount)}" if amount else "Next to nothing"
        words = f"{weight} to carry."
        if item.capacity:
            words += f" With it you can carry {measured(world, item.capacity)} more."
        world.show(viewer, Line("detail", [text(words)], "quiet"))
    if contents := world.items(thing.id):
        inside = join(grouped(world, contents, View(world, viewer)))
        world.show(viewer, Line("detail", [text("Inside: "), *inside, text(".")], "quiet"))


def show_offers(world: World, viewer: Entity, thing: Entity) -> None:
    """List what else can be done with something here."""
    name = world.name(thing) if thing.kind != "item" else f"the {world.name(thing)}"
    offers = [
        [link(f"{verb} {name}")]
        for owner, verb, _ in Reader(world, viewer).actions()
        if owner is thing
    ]
    if offers:
        choices = join(offers, "or")
        world.show(viewer, Line("offers", [text("You could "), *choices, text(".")], "quiet"))
