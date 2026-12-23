"""Live things. An entity is identity, a location, flags, and typed components."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, cast

from pydantic import TypeAdapter
from pydantic_core import PydanticSerializationError

Scalar = str | int | float | bool
_SCALARS = (str, int, float, bool)

log = logging.getLogger("inkwold.world")

_known: set[type[Component]] = set()
"""Every class some game has registered. Anything else could not be saved."""

_looking = False


def looking() -> bool:
    """Whether the world is only being looked at, and must not change."""
    return _looking


@contextmanager
def _mode(look: bool) -> Iterator[None]:
    global _looking
    before, _looking = _looking, look
    try:
        yield
    finally:
        _looking = before


def only_looking() -> Any:
    """Drawing a screen or completing a word: nothing here may leave a trace in the world."""
    return _mode(True)


def changing() -> Any:
    """Applying an input, even when asked to by something that was only looking."""
    return _mode(False)


class Component:
    """Base for live state attached to an entity. Subclasses are plain dataclasses."""

    __slots__ = ()


class ComponentTypes:
    """The component classes a game uses, by the name they are saved under."""

    def __init__(self) -> None:
        self._adapters: dict[str, TypeAdapter[Any]] = {}
        self._names: dict[type[Component], str] = {}

    def add(self, name: str, cls: type[Component]) -> None:
        if name in self._adapters:
            raise ValueError(f"component {name!r} is already registered")
        self._adapters[name] = TypeAdapter(cls)
        _known.add(cls)
        self._names[cls] = name

    def dump(self, component: Component) -> tuple[str, Any]:
        name = self._names.get(type(component), "")
        if not name:
            raise TypeError(f"{type(component).__name__} is not registered with add_component")
        return name, self._adapters[name].dump_python(component, mode="json")

    def load(self, name: str, data: Any) -> Component | None:
        """Rebuild a component. Unknown names (a removed feature) load as nothing."""
        adapter = self._adapters.get(name)
        if adapter is None:
            log.warning("saved part is no longer known", extra={"part": name})
            return None
        return cast(Component, adapter.validate_python(data))


def _check_saved(cls: type[Component]) -> None:
    if cls not in _known:
        raise TypeError(
            f"{cls.__name__} would not be saved; register it with "
            f"game.add_component({cls.__name__.lower()!r}, {cls.__name__})"
        )


@dataclass(slots=True, eq=False)
class Entity:
    """A room, item, NPC, player, or the world itself.

    ``proto`` names the definition it came from. Authored facts are always read through the
    definition, so publishing an edit changes existing instances at once; only what is
    stored here is the instance's own.
    """

    id: str
    kind: str
    proto: str | None = None
    place: str | None = None
    """The id of what it is directly in: a room, a container or a character."""
    name: str = ""
    """A name of its own, overriding the definition's."""
    vars: dict[str, Scalar] = field(default_factory=dict)
    """Flags that content sets and tests."""
    parts: dict[type[Component], Component] = field(default_factory=dict)

    def get[C: Component](self, cls: type[C]) -> C | None:
        """The component, or None if the entity has none."""
        return cast("C | None", self.parts.get(cls))

    def need[C: Component](self, cls: type[C]) -> C:
        """The component, created empty if the entity does not have one yet.

        While a screen is being drawn the empty one is lent and not kept, so that looking
        never changes the world.
        """
        found = self.parts.get(cls)
        if found is None:
            _check_saved(cls)
            found = cls()
            if not _looking:
                self.parts[cls] = found
        return cast(C, found)

    def put(self, component: Component) -> None:
        """Attach a component, in place of any the entity has of that class."""
        _check_saved(type(component))
        self.parts[type(component)] = component

    def has(self, cls: type[Component]) -> bool:
        """Whether the entity has this component."""
        return cls in self.parts

    def drop[C: Component](self, cls: type[C]) -> C | None:
        """Take a component away. Returns it, if there was one."""
        return cast("C | None", self.parts.pop(cls, None))

    def dump(self, types: ComponentTypes) -> dict[str, Any]:
        """This entity as plain data."""
        out: dict[str, Any] = {"id": self.id, "kind": self.kind}
        for name in ("proto", "place", "name"):
            value = getattr(self, name)
            if value:
                out[name] = value
        flags = {k: v for k, v in self.vars.items() if isinstance(v, _SCALARS)}
        if flags:
            out["vars"] = flags
        for name in self.vars.keys() - flags.keys():
            log.error("flag is not plain data, so it was not saved", extra={"part": name})
        parts = {}
        for part in self.parts.values():
            try:
                name, body = types.dump(part)
            except PydanticSerializationError:
                # One bad value must not stop everything else from being saved.
                log.exception("part could not be saved", extra={"part": type(part).__name__})
            else:
                parts[name] = body
        if parts:
            out["parts"] = dict(sorted(parts.items()))
        return out

    @classmethod
    def load(cls, data: dict[str, Any], types: ComponentTypes) -> Entity:
        """Rebuild an entity from plain data."""
        entity = cls(
            data["id"],
            data["kind"],
            data.get("proto"),
            data.get("place"),
            data.get("name", ""),
            dict(data.get("vars", {})),
        )
        for name, raw in data.get("parts", {}).items():
            part = types.load(name, raw)
            if part is not None:
                entity.parts[type(part)] = part
        return entity
