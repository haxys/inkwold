"""Taking every trace of someone out of what the world remembers.

Someone new may be given a name that somebody else had, and an id is made from a name. Anything
that still named the last one would then be about the new one.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from typing import Any

from engine.world.entity import Entity


def forget(entity: Entity, id: str) -> None:
    """Make an entity's flags and components say nothing about whoever had this id."""
    _scrub(entity.vars, id)
    for part in entity.parts.values():
        _scrub(part, id)


def _scrub(value: Any, id: str) -> None:
    """Drop entries that are about someone, and blank the fields that name them."""
    if isinstance(value, dict):
        for key in [k for k, held in value.items() if k == id or _is_about(held, id)]:
            del value[key]
        for held in value.values():
            _scrub(held, id)
    elif isinstance(value, list):
        value[:] = [held for held in value if not _is_about(held, id)]
        for held in value:
            _scrub(held, id)
    elif is_dataclass(value):
        for each in fields(value):
            held = getattr(value, each.name)
            if held == id:
                setattr(value, each.name, "")
            else:
                _scrub(held, id)


def _is_about(held: Any, id: str) -> bool:
    """Whether an entry is someone's id, or a record with a field that is."""
    if is_dataclass(held):
        return any(getattr(held, each.name) == id for each in fields(held))
    return bool(held == id)
