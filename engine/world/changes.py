"""Telling what has changed since the world was last saved.

Rules change components freely, down to a number in a list, so nothing announces a change. Each
entity is pressed into bytes instead, and the bytes compared. That is many times cheaper than
writing it out, so a world may hold a great deal that is asleep.
"""

from __future__ import annotations

import pickle
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from engine.world.entity import ComponentTypes, Entity

type Print = object
"""What an entity looked like. Equal prints mean that nothing about it has changed."""


@dataclass(frozen=True, slots=True)
class Changes:
    """What a save has to write."""

    bodies: dict[str, dict[str, Any]]
    """Every new or changed entity, as plain data."""
    gone: tuple[str, ...] | None
    """What is no longer there. None on the first save, when only what is in ``bodies`` is."""
    prints: dict[str, Print]


class Ledger:
    """What each entity looked like when it was last saved."""

    def __init__(self) -> None:
        self._prints: dict[str, Print] | None = None

    def compare(self, entities: Mapping[str, Entity], types: ComponentTypes) -> Changes:
        """What differs from the last save. Nothing is noted until ``saved``."""
        before, now = self._prints, {id: _print(entity) for id, entity in entities.items()}
        if before is None:
            return Changes({id: e.dump(types) for id, e in entities.items()}, None, now)
        changed = {
            id: entities[id].dump(types)
            for id, print in now.items()
            if print is None or before.get(id) != print
        }
        return Changes(changed, tuple(before.keys() - now.keys()), now)

    def saved(self, changes: Changes) -> None:
        """Those changes are on disk, so compare with them from now on."""
        self._prints = changes.prints


def _print(entity: Entity) -> Print:
    """An entity's print, or None for one that has to be written every time."""
    try:
        parts = pickle.dumps(list(entity.parts.values()), 5) if entity.parts else b""
        return (entity.proto, entity.place, entity.name, tuple(entity.vars.items()), parts)
    except Exception:  # Something that can't be saved. Writing the entity out says what.
        return None
