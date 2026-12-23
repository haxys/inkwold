"""An immutable set of loaded definitions, and the problems found while loading them."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from typing import Any, cast

from engine.content.problems import Fault, Key, Problem, place
from engine.content.rules import RuleBook
from engine.content.types import ContentType, Definition, references, rules_in
from engine.content.validation import validate
from engine.text import listing, near_miss


def digest(raw: Any) -> str:
    """A stable fingerprint of authored data, ignoring comments and formatting."""
    canonical = json.dumps(raw, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def _exact(raw: Any) -> str:
    return json.dumps(raw, ensure_ascii=False, default=str)


FEW = 12
"""As many names as an error message can list and still be read."""


@dataclass(frozen=True, slots=True)
class Entry:
    """One definition with its authored data and where it came from."""

    type: str
    id: str
    raw: Any
    definition: Definition
    path: Path | None = None
    line: int = 0
    readonly: bool = False

    @property
    def key(self) -> Key:
        return self.type, self.id

    @property
    def digest(self) -> str:
        return digest(self.raw)


@dataclass(frozen=True, slots=True)
class Change:
    """Replace, create (``raw`` given) or delete (``raw`` is None) one definition."""

    type: str
    id: str
    raw: Any

    @property
    def key(self) -> Key:
        return self.type, self.id


class ContentTypes:
    """The content types available in one game, by name and by model."""

    def __init__(self, types: Iterable[ContentType]) -> None:
        self.by_name: dict[str, ContentType] = {}
        self._by_model: dict[type[Definition], str] = {}
        for content_type in types:
            self.add(content_type)

    def add(self, content_type: ContentType) -> None:
        if content_type.name in self.by_name:
            raise ValueError(f"content type {content_type.name!r} is already registered")
        self.by_name[content_type.name] = content_type
        self._by_model[content_type.model] = content_type.name

    def name_of(self, model: type[Definition]) -> str:
        return self._by_model[model]


@dataclass(frozen=True)
class ContentSet:
    """All definitions of a running world. Changing content makes a new set."""

    types: ContentTypes
    book: RuleBook
    entries: Mapping[Key, Entry] = field(default_factory=lambda: MappingProxyType({}))

    @cached_property
    def _tables(self) -> dict[str, dict[str, Definition]]:
        tables: dict[str, dict[str, Definition]] = {name: {} for name in self.types.by_name}
        for (kind, id), entry in sorted(self.entries.items()):
            tables[kind][id] = entry.definition
        return tables

    def all[D: Definition](self, model: type[D]) -> Mapping[str, D]:
        """Every definition of a type, by id."""
        return cast(Mapping[str, D], self._tables[self.types.name_of(model)])

    def find[D: Definition](self, model: type[D], id: str | None) -> D | None:
        """One definition, or None."""
        return self.all(model).get(id) if id else None

    def need[D: Definition](self, model: type[D], id: str) -> D:
        """One definition. It is an error if there is none."""
        found = self.find(model, id)
        if found is None:
            raise KeyError(f"no {self.types.name_of(model)} called {id!r}")
        return found

    @cached_property
    def digest(self) -> str:
        """A fingerprint of all of it."""
        return digest([[k, i, e.digest] for (k, i), e in sorted(self.entries.items())])

    def cached[T](self, name: str, build: Callable[[ContentSet], T]) -> T:
        """Memoise something derived from this content, such as a route table."""
        store: dict[str, Any] = self.__dict__.setdefault("_derived", {})
        if name not in store:
            store[name] = build(self)
        return cast(T, store[name])

    def patched(self, changes: Iterable[Change]) -> tuple[ContentSet, list[Problem]]:
        """Apply changes. Invalid ones are reported and skipped; the rest still apply."""
        entries = dict(self.entries)
        problems: list[Problem] = []
        for change in changes:
            if change.raw is None:
                entries.pop(change.key, None)
                continue
            kind, id, raw = change.type, change.id, change.raw
            definition, faults = validate(self.types.by_name[kind], id, raw, self.book)
            for spot, message in faults:
                where, fatal = place(kind, id, spot), definition is None
                problems.append(Problem(where, message, key=change.key, fatal=fatal))
            if definition is not None:
                old = entries.get(change.key)
                path, line = (old.path, old.line) if old else (None, 0)
                entries[change.key] = Entry(kind, id, raw, definition, path, line)
        return ContentSet(self.types, self.book, MappingProxyType(entries)), problems

    def located(self, newer: ContentSet) -> ContentSet:
        """These same definitions, with their places in files as in ``newer``."""
        entries = {
            key: replace(entry, path=now.path, line=now.line, readonly=now.readonly)
            if (now := newer.entries.get(key))
            else entry
            for key, entry in self.entries.items()
        }
        return ContentSet(self.types, self.book, MappingProxyType(entries))

    def keeping(self, entry: Entry) -> ContentSet:
        """This set with one more definition in it."""
        return ContentSet(
            self.types, self.book, MappingProxyType({**self.entries, entry.key: entry})
        )

    def differences(self, newer: ContentSet) -> list[Change]:
        """The changes that turn this set into ``newer``.

        Order within a definition counts: rules may go through a room's exits one by one.
        """
        changes = [
            Change(k[0], k[1], e.raw)
            for k, e in sorted(newer.entries.items())
            if k not in self.entries or _exact(self.entries[k].raw) != _exact(e.raw)
        ]
        gone = [Change(k[0], k[1], None) for k in sorted(self.entries) if k not in newer.entries]
        return changes + gone

    def check_links(
        self, only: set[Key] | None = None, broken: Callable[[Key], bool] = lambda key: False
    ) -> list[Problem]:
        """Find references to things that do not exist, and rules that can never work.

        ``broken`` names definitions already reported as unusable. References to those are
        fine in themselves, and reporting them would bury the real mistake.
        """
        return [
            Problem(
                place(entry.type, entry.id, spot), message, entry.path, entry.line, key, fatal=False
            )
            for key, entry in sorted(self.entries.items())
            if only is None or key in only
            for spot, message in self._misfits(entry.definition, broken)
        ]

    def _misfits(self, definition: Definition, broken: Callable[[Key], bool]) -> Iterator[Fault]:
        """What in a definition doesn't fit with everything else there is."""
        for spot, kind, target in references(definition):
            key, known = (kind, target), self._registered(kind)
            if target not in known and key not in self.entries and not broken(key):
                hint = near_miss(target, self.ids(kind))
                if not hint and known and len(known) <= FEW:
                    hint = f"; there is {listing(sorted(known))}"
                yield spot, f"there is no {kind} called {target!r}{hint}"
        yield from definition.misfits(self)
        for spot, rule in rules_in(definition):
            for message in rule.faults(self):
                yield spot, message

    def _registered(self, kind: str) -> Mapping[str, Any]:
        """What a game names in Python and content may refer to, for the kinds that work so."""
        tables: dict[str, Mapping[str, Any]] = {
            "event": self.book.events,
            "goal": self.book.goals,
            "group": self.book.groups,
        }
        return tables.get(kind, {})

    def ids(self, kind: str) -> list[str]:
        """Everything a reference of this kind may name."""
        if registered := self._registered(kind):
            return list(registered)
        return [i for k, i in self.entries if k == kind]

    def users_of(self, type: str, id: str) -> list[Key]:
        """Definitions that refer to this one."""
        return [
            key
            for key, entry in sorted(self.entries.items())
            if any(k == type and t == id for _, k, t in references(entry.definition))
        ]
