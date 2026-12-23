"""Finding what a player's words name: people, things, scenery and ways out."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from engine.content.contentset import ContentSet
from engine.content.definitions import COMPASS, Item, Npc, Room
from engine.content.types import read
from engine.play.parsing.reader import Detail, Reader
from engine.play.parsing.words import EXACT, Word, best_named, key_words, quoted, score
from engine.text import listing
from engine.world.components import Attention
from engine.world.entity import Entity
from engine.world.world import World

PRONOUN_WORDS = {"it": "it", "him": "person", "her": "person", "them": "person", "they": "person"}
ORDINALS = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "other": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "last": -1,
}
SHORT_WAYS = {
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
    "ne": "northeast",
    "nw": "northwest",
    "se": "southeast",
    "sw": "southwest",
    "u": "up",
    "d": "down",
    "inside": "in",
    "outside": "out",
    "upstairs": "up",
    "downstairs": "down",
}


@dataclass(frozen=True, slots=True)
class Found:
    """What a slot matched."""

    value: Any


@dataclass(frozen=True, slots=True)
class Unsure:
    """More than one fit. Each option is a label and the token that picks it."""

    options: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class Missing:
    """Why a slot matched nothing. The closest miss is what the player is told."""

    message: str
    closeness: int = 0


Match = Found | Unsure | Missing
"""What looking for a slot's words comes to."""


def one_of[T](best: Sequence[T], option: Callable[[T], tuple[str, str]], missing: str) -> Match:
    """What the best fits come to: the one there is, a question, or ``missing``.

    ``option`` gives the label of each and the words that would pick it.
    """
    if not best:
        return Missing(missing)
    return Found(best[0]) if len(best) == 1 else Unsure(tuple(map(option, best)))


# --- People and things ------------------------------------------------------------------------


def names_of(world: World, entity: Entity) -> tuple[str, ...]:
    """Everything an entity can be called."""
    definition = world.definition(entity)
    nouns = definition.nouns if isinstance(definition, (Item, Npc)) else ()
    return (world.name(entity), *nouns)


def match_entity(
    reader: Reader, query: Sequence[Word], candidates: Sequence[Entity], missing: str
) -> Match:
    """Resolve a noun phrase against candidate entities."""
    if mark := mark_of(query):
        found = next((c for c in candidates if c.id == mark[1:]), None)
        return Found(found) if found else _gone(reader, mark, missing)
    wanted = key_words(query)
    if not wanted:
        return Missing(missing)
    if len(wanted) == 1 and wanted[0] in PRONOUN_WORDS:
        return _spoken_of(reader, wanted[0], candidates)
    number, noun = _counted(wanted)
    best = best_named(noun, ((c, names_of(reader.world, c)) for c in candidates))
    if not best:
        return Missing(missing)
    if number:
        return _nth(best, number, other=wanted[0] == "other")
    return _one_kind(reader.world, best)


def mark_of(query: Sequence[Word]) -> str:
    """The id that a link carries, if this came from one: *#npc/yard.wren*."""
    said = quoted(query)
    return said if said.startswith("#") and " " not in said else ""


def _gone(reader: Reader, mark: str, missing: str) -> Missing:
    """Why a link no longer works, by name: the player never typed, or saw, the id in it."""
    world = reader.world
    thing = world.get(mark[1:])
    if thing is None or thing.kind == "room":
        return Missing(missing.replace(f"“{mark}”", "that"))
    name = world.name(thing)
    if thing in reader.reachable():
        return Missing(missing.replace(mark, name))
    return Missing(f"{name if thing.kind != 'item' else f'The {name}'} isn't here any more.")


def _spoken_of(reader: Reader, pronoun: str, candidates: Sequence[Entity]) -> Match:
    """Whoever or whatever *her* or *it* was last."""
    attention = reader.player.get(Attention)
    last = attention.last.get(PRONOUN_WORDS[pronoun]) if attention else None
    found = next((c for c in candidates if c.id == last), None)
    return Found(found) if found else Missing(f"I'm not sure who or what you mean by “{pronoun}”.")


def _counted(wanted: Sequence[str]) -> tuple[int, Sequence[str]]:
    """“second lamp” and “lamp 2” as 2 and the lamp. 0 if nobody is counting, -1 for the last."""
    if len(wanted) > 1 and wanted[0] in ORDINALS:
        return ORDINALS[wanted[0]], wanted[1:]
    if len(wanted) > 1 and wanted[-1].isdecimal():
        return int(wanted[-1]), wanted[:-1]
    return 0, wanted


def _nth(best: Sequence[Entity], number: int, other: bool) -> Match:
    index = number - 1 if number > 0 else len(best) - 1
    if other:
        index = min(index, len(best) - 1)  # The other may be the last.
    return Found(best[index]) if index < len(best) else Missing("There aren't that many.")


def _one_kind(world: World, best: Sequence[Entity]) -> Match:
    """The first of several, if they are all alike. Otherwise which kind is a fair question."""
    kinds: dict[tuple[str, str], Entity] = {}
    for candidate in best:
        kinds.setdefault((candidate.proto or candidate.id, world.name(candidate)), candidate)
    if len(kinds) == 1:
        return Found(best[0])
    return Unsure(tuple((world.label(c), f"#{c.id}") for c in kinds.values()))


def is_named(reader: Reader, words: Sequence[Word], owner: Entity) -> bool:
    """Whether words name this thing, however many like it there are: *the other loaf*."""
    if isinstance(match_entity(reader, words, [owner], ""), Found):
        return True
    said = [w for w in words if key_words([w])]
    counted = len(said) > 1 and said[0].low in ORDINALS
    return counted and isinstance(match_entity(reader, said[1:], [owner], ""), Found)


# --- Anything in sight ------------------------------------------------------------------------


def match_thing(reader: Reader, query: Sequence[Word]) -> Match:
    """Anything that can be looked at: entities first, then scenery, then the place itself.

    What is called exactly that comes before what only sounds like it.
    """
    world, wanted, marked = reader.world, key_words(query), mark_of(query)
    if wanted and not marked and (scenery := _plainly_scenery(reader, wanted)):
        return Found(scenery)
    result = match_entity(
        reader, query, reader.reachable(), f"You don't see “{quoted(query)}” here."
    )
    if isinstance(result, Found) and (
        query[0].raw.startswith("#") or score(wanted, names_of(world, result.value), False)
    ):
        return result
    if details := best_named(wanted, ((d, d.names) for d in reader.details())):
        return Found(details[0])
    if wanted in (["me"], ["myself"], ["self"]):
        return Found(reader.player)
    return result


def _plainly_scenery(reader: Reader, wanted: Sequence[str]) -> Detail | None:
    """Scenery called exactly that, or this very room, unless someone or something is."""
    world = reader.world
    entity = max((score(wanted, names_of(world, e), False) for e in reader.reachable()), default=0)
    if entity >= EXACT:
        return None
    scored = [(score(wanted, d.names, False), d) for d in reader.details()]
    exact = next((detail for fit, detail in scored if fit >= EXACT), None)
    if exact or entity or any(fit for fit, _ in scored):
        return exact
    room = world.place(reader.here)
    if room is None or not score(wanted, [room.name], False):
        return None
    return Detail(room.name, read(room.description, world.context(reader.player, reader.here)))


# --- Ways out ---------------------------------------------------------------------------------


def exit_words(content: ContentSet) -> frozenset[str]:
    """Every one-word way out used anywhere, such as a ship's *fore* and *aft*."""

    def gather(content: ContentSet) -> frozenset[str]:
        return frozenset(
            way for room in content.all(Room).values() for way in room.exits if " " not in way
        )

    return content.cached("exit words", gather)


def is_way(content: ContentSet, word: str) -> bool:
    """Whether a word is a direction somewhere, if not here."""
    way = SHORT_WAYS.get(word, word)
    return way in COMPASS or way in exit_words(content)


def find_exit(reader: Reader, query: Sequence[Word]) -> Match:
    """A way out, by its direction, its label or where it leads."""
    wanted, ways = key_words(query), reader.ways()
    room = reader.world.place(reader.here)
    labels = {way: room.exits[way].label for way in ways} if room else {}
    if wanted == ["door"] and ways and not any("door" in label for label in labels.values()):
        return _one_way(list(ways))
    if len(wanted) > 1 and wanted[-1] == "door":
        wanted = wanted[:-1]
    said = " ".join(wanted)
    way = SHORT_WAYS.get(said, said)
    if way in ways:
        return Found(way)
    if is_way(reader.world.content, way):
        others = f" You can go {listing(sorted(ways), 'or')}." if ways else ""
        return Missing(f"You can't go {way} from here.{others}", 2)
    named = [
        (way, [name for name in (way, labels.get(way), _leads_to(reader.world, to)) if name])
        for way, to in ways.items()
    ]
    if best := best_named(said.split(), named, slips=False):
        return _one_way(best)
    return Missing(f"There's no way “{quoted(query)}” from here.")


def _leads_to(world: World, ref: str) -> str:
    room = world.room(ref)
    return world.name(room) if room else ""


def _one_way(ways: Sequence[str]) -> Match:
    return Found(ways[0]) if len(ways) == 1 else Unsure(tuple((way, way) for way in ways))
