"""Who and what exists, where each is, and who is awake.

Order is kept throughout: it decides who acts first, and so which random number each gets.
"""

from __future__ import annotations

from typing import Any

from engine.world.components import Presence
from engine.world.entity import Entity


class Population:
    """Every entity by id, with an index of what is inside what."""

    def __init__(self) -> None:
        self.entities: dict[str, Entity] = {}
        self.online: dict[str, None] = {}
        """The players who are connected, in the order they arrived."""
        self._inside: dict[str, dict[str, None]] = {}
        self._kinds: dict[str, dict[str, Entity]] = {}

    def add(self, entity: Entity) -> Entity:
        self.entities[entity.id] = entity
        self._kinds.setdefault(entity.kind, {})[entity.id] = entity
        if entity.place:
            self._inside.setdefault(entity.place, {})[entity.id] = None
        presence = entity.get(Presence)
        if presence and presence.online:
            self.online[entity.id] = None
        return entity

    def put(self, entity: Entity, place: str) -> None:
        """Move something, to be last among what is there."""
        self._lift(entity)
        entity.place = place
        self._inside.setdefault(place, {})[entity.id] = None

    def remove(self, entity: Entity) -> None:
        """Take away an entity and everything in it."""
        for inner in self.inside(entity.id):
            self.remove(inner)
        self._inside.pop(entity.id, None)
        self._lift(entity)
        self.online.pop(entity.id, None)
        self.entities.pop(entity.id, None)
        self._kinds.get(entity.kind, {}).pop(entity.id, None)

    def _lift(self, entity: Entity) -> None:
        if entity.place:
            self._inside.get(entity.place, {}).pop(entity.id, None)

    def inside(self, place: str) -> list[Entity]:
        return [self.entities[id] for id in self._inside.get(place, ())]

    def of_kind(self, kind: str) -> list[Entity]:
        return list(self._kinds.get(kind, {}).values())

    # --- Saving ------------------------------------------------------------------------------

    def order(self) -> dict[str, Any]:
        """The order everything is in, as plain data."""
        return {
            "ids": list(self.entities),
            "online": list(self.online),
            "order": {place: list(ids) for place, ids in self._inside.items() if ids},
        }

    def arrange(self, order: dict[str, Any]) -> None:
        """Put everything back into a saved order."""
        for place, ids in order["order"].items():
            held = self._inside.get(place, {})
            self._inside[place] = {id: None for id in ids if id in held} | held
        self.online = {id: None for id in order["online"] if id in self.online}
