"""How many of something, in words."""

from __future__ import annotations

from engine.content.definitions import Item, Npc, Room
from engine.text import article, pluralise


def place_name(room: Room | None) -> str:
    return room.name if room else "somewhere"


def several(thing: Item | Npc | None, count: int, unknown: str = "something") -> str:
    """So many of something, or the name of somebody of whom there is only one."""
    if thing is None:
        return unknown
    if isinstance(thing, Npc) and not thing.many:
        return thing.name
    return f"{count} {thing.plural or pluralise(thing.name)}" if count > 1 else article(thing.name)
