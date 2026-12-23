"""Looking over what a builder has changed, before anyone else sees it."""

from __future__ import annotations

import difflib
from collections.abc import Container, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from engine.content.contentset import Change, ContentSet
from engine.content.definitions import Room
from engine.content.problems import Key, Problem, place
from engine.content.rules import Effect
from engine.content.types import Definition, references, rules_in
from engine.content.yaml import dump_yaml, parse_yaml
from engine.studio.author import Author


@dataclass(frozen=True, slots=True)
class Difference:
    """How one definition was changed."""

    type: str
    id: str
    verb: str
    lines: tuple[str, ...]


def difference(type: str, id: str, before: Any, after: Any) -> Difference:
    """What differs between two versions of a definition. None is one that does not exist."""
    verb = "delete" if after is None else "create" if before is None else "change"
    old, new = (dump_yaml(raw).splitlines() if raw is not None else [] for raw in (before, after))
    lines = difflib.unified_diff(old, new, lineterm="", n=1)
    return Difference(type, id, verb, tuple(lines)[2:])


def overreach(
    author: Author, changes: Iterable[Change], live: ContentSet, content: ContentSet
) -> list[Problem]:
    """What changes would newly do outside the areas their author may build in."""
    if author.may_edit("*"):
        return []
    problems = []
    for change in changes:
        old, entry = live.entries.get(change.key), content.entries.get(change.key)
        if entry is None or change.raw is None:
            continue
        allowed = set(_reach(old.definition, live)) if old else set()
        for kind, target in dict.fromkeys(_reach(entry.definition, content)):
            area = target.partition(".")[0]
            if (kind, target) not in allowed and not (target and author.may_edit(area)):
                where, words = place(*change.key), _why_not(kind, target, area)
                problems.append(Problem(where, words, key=change.key, fatal=False))
    return problems


def _why_not(kind: str, target: str, area: str) -> str:
    if not target:
        return f"{kind!r} is felt everywhere, so only those who may build anywhere can publish this"
    if kind == "way":
        return f"{target} has no way here. Someone who may build in {area!r} must make one first"
    return f"this acts on {kind} {target}, and you may not build in {area!r}"


def advice(
    changes: Iterable[Change], content: ContentSet, needed: Container[Key]
) -> Iterator[Problem]:
    """Things about changes that are allowed, but probably not meant.

    ``content`` has the changes in it. ``needed`` names what the game can't do without.
    """
    reached = {exit.to for room in content.all(Room).values() for exit in room.exits.values()}
    for change in changes:
        entry = content.entries.get(change.key)
        room = entry.definition if entry and isinstance(entry.definition, Room) else None
        notes = []
        if change.type == "area" and change.raw is None:
            left = sum(id.startswith(f"{change.id}.") for _, id in content.entries)
            notes += [f"{left} things in this area will still be there"] if left else []
        if room and not room.exits:
            notes.append("there is no way out, so anyone who gets in is stuck")
        if room and change.id not in reached and change.key not in needed:
            notes.append("nothing leads here yet; “build link” joins it to a room")
        if entry and isinstance(change.raw, dict):
            sample = parse_yaml(content.types.by_name[change.type].example)
            notes += _left_alone(sample, change.raw)
        for note in notes:
            yield Problem(place(*change.key), note, fatal=False)


def _left_alone(sample: dict[str, Any], raw: dict[str, Any]) -> list[str]:
    """Sentences that are still as the sample had them.

    A word like “bench” may well be what was meant. A sentence hardly ever is.
    """
    return [
        f"{name} is still the sample text"
        for name, value in sample.items()
        if value == raw.get(name) and " " in str(value) and name != "start"
    ]


def _reach(definition: Definition, content: ContentSet) -> Iterator[tuple[str, str]]:
    """What a definition acts on, as ``(type, id)``, or ``(effect, "")`` for the whole world.

    A way out of the area counts as ``way`` unless there is one coming back.
    """
    types = content.types.by_name
    for _, rule in rules_in(definition):
        if not isinstance(rule, Effect):
            continue
        if rule.worldwide():
            yield rule.rule_name, ""
        for _, kind, target in references(rule):
            if kind in types and not types[kind].shared:
                yield kind, target
    if isinstance(definition, Room):
        for exit in definition.exits.values():
            there = content.find(Room, exit.to)
            back = there and any(
                e.to.partition(".")[0] == definition.area for e in there.exits.values()
            )
            if exit.to.partition(".")[0] != definition.area and not back:
                yield "way", exit.to
