"""Changing one field of a definition, named by a dotted path such as ``exits.north``."""

from __future__ import annotations

from typing import Any

from engine.studio.author import Rejected

APPEND = "+"
"""Ends a path to a list that something is to be added to."""


def steps_of(path: str) -> list[str]:
    """The names and positions along a path."""
    return [step for step in path.rstrip(APPEND).split(".") if step]


def change(raw: Any, path: str, value: Any) -> None:
    """Put a value at a path, adding whatever leads to it. None takes away what is there."""
    steps = steps_of(path)
    if not steps:
        raise Rejected("Name the field to change, such as description or exits.north.")
    *leading, last = steps
    node = raw
    for step, following in zip(leading, steps[1:], strict=True):
        node = _into(node, step, [] if following.isdecimal() else {})
    if path.endswith(APPEND):
        items = _into(node, last, [])
        if not isinstance(items, list):
            raise Rejected(f"{path.rstrip(APPEND)} is not a list, so nothing can be added to it.")
        items.append(value)
    elif isinstance(node, list):
        position = _position(node, last)
        node[position : position + 1] = [] if value is None else [value]
    elif not isinstance(node, dict):
        raise Rejected(f"{'.'.join(leading)} has no fields inside it.")
    elif value is not None:
        node[last] = value
    elif node.pop(last, None) is None:
        raise Rejected(f"{path} is not set.")


def _into(node: Any, step: str, empty: Any) -> Any:
    """What is inside at a step. If a mapping has nothing to go into there, put ``empty``."""
    if isinstance(node, list):
        return node[_position(node, step)]
    if not isinstance(node, dict):
        raise Rejected(f"There is nothing inside to reach {step!r}.")
    if not isinstance(node.get(step), (dict, list)):
        node[step] = empty
    return node[step]


def _position(items: list[Any], step: str) -> int:
    if not (step.isascii() and step.isdecimal()) or int(step) >= len(items):
        raise Rejected(f"There is no item {step}; the list has {len(items)}, counted from 0.")
    return int(step)
