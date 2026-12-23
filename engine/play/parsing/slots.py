"""The kinds of thing a command can ask for."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from engine.play.parsing.nouns import (
    Found,
    Match,
    Missing,
    find_exit,
    mark_of,
    match_entity,
    match_thing,
    one_of,
)
from engine.play.parsing.reader import Reader
from engine.play.parsing.words import Word, best_named, key_words, quoted, unsplit
from engine.world.entity import Entity


@dataclass(frozen=True, slots=True)
class Slot:
    """A kind of thing a command can ask for."""

    name: str
    describe: str
    resolve: Callable[[Reader, Sequence[Word]], Match]
    complete: Callable[[Reader], Iterable[str]] = lambda reader: ()
    gives: Literal["entity", "text", "number", "value"] = "value"
    """How a command reads it: ``turn.entity``, ``turn.text``, ``turn.number`` or ``turn.args``."""


def choice_slot(
    name: str,
    describe: str,
    choices: Callable[[Reader], Mapping[str, Sequence[str]]],
    missing: str,
) -> Slot:
    """A slot for picking from a list: ``choices(reader)`` gives each value the names it goes by.

    ``missing`` is what to say when nothing fits, with ``{}`` where the player's words go.
    """

    def resolve(reader: Reader, query: Sequence[Word]) -> Match:
        listed, wanted = choices(reader), key_words(query)
        exact = " ".join(wanted).removeprefix("#")  # A link marks an id so that it isn't echoed.
        if exact in listed:
            return Found(exact)
        return one_of(
            best_named(wanted, listed.items()),
            lambda value: (listed[value][0], value),
            missing.format(quoted(query)),
        )

    def complete(reader: Reader) -> Iterable[str]:
        return [names[0] for names in choices(reader).values()]

    return Slot(name, describe, resolve, complete)


def _entity_slot(
    name: str, describe: str, scope: Callable[[Reader], list[Entity]], missing: str
) -> Slot:
    def resolve(reader: Reader, query: Sequence[Word]) -> Match:
        return match_entity(reader, query, scope(reader), missing.format(quoted(query)))

    def complete(reader: Reader) -> Iterable[str]:
        return [reader.world.name(e) for e in scope(reader)]

    return Slot(name, describe, resolve, complete, gives="entity")


def _things(reader: Reader) -> Iterable[str]:
    yield from (reader.world.name(e) for e in reader.reachable())
    yield from (detail.names[0] for detail in reader.details())


def _known_place(reader: Reader, query: Sequence[Word]) -> Match:
    known = reader.explored()
    if mark := mark_of(query):
        known = [room for room in known if room.id == mark[1:]]
    return match_entity(reader, query, known, f"You don't know the way to “{quoted(query)}” yet.")


def _number(reader: Reader, query: Sequence[Word]) -> Match:
    if len(query) == 1 and re.fullmatch(r"\d{1,6}", query[0].low):
        return Found(int(query[0].low))
    return Missing("That needs a number.", closeness=-1)


def _sum(reader: Reader, query: Sequence[Word]) -> Match:
    """An amount of whatever this game uses for money, which has to be named."""
    money = reader.world.game.money
    if money and len(query) == 2 and query[1].low in money.units:
        return _number(reader, query[:1])
    return Missing("That needs an amount of money.", closeness=-1)


def _word(reader: Reader, query: Sequence[Word]) -> Match:
    return Found(query[0].raw) if len(query) == 1 else Missing("")


def _verbatim(reader: Reader, query: Sequence[Word]) -> Match:
    return Found(unsplit(query))


ENGINE_SLOTS: tuple[Slot, ...] = (
    Slot("thing", "anything you can see", match_thing, _things, gives="entity"),
    _entity_slot("held", "something you carry", Reader.carried, "You aren't carrying “{}”."),
    _entity_slot(
        "lying", "something here that nobody holds", Reader.lying, "There's no “{}” here to take."
    ),
    _entity_slot("character", "someone here", Reader.people, "There's no “{}” here."),
    _entity_slot(
        "npc",
        "someone here who is not a player",
        Reader.npcs,
        "There's no “{}” here to talk to.",
    ),
    _entity_slot(
        "container",
        "something that holds things",
        lambda r: [e for e in r.reachable() if r.world.is_container(e)],
        "“{}” isn't something you can put things in.",
    ),
    _entity_slot(
        "anyone",
        "any connected player",
        lambda r: [p for p in r.world.players() if p is not r.player],
        "Nobody called “{}” is awake right now.",
    ),
    Slot("exit", "a way out", find_exit, Reader.ways, gives="text"),
    Slot(
        "place",
        "somewhere you have been",
        _known_place,
        lambda r: [r.world.name(room) for room in r.explored()],
        gives="entity",
    ),
    Slot("number", "a number", _number, gives="number"),
    Slot("sum", "an amount of money", _sum, gives="number"),
    Slot("words", "any words", _verbatim, gives="text"),
    Slot("word", "one word", _word, gives="text"),
)
