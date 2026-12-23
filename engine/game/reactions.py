"""Who wants to know when something happens."""

from __future__ import annotations

from typing import Any

from engine.game.extensions import Handler
from engine.world.events import Event


class Reactions:
    """The handlers for each type of event. One for a type also hears its subclasses."""

    def __init__(self) -> None:
        self._handlers: dict[type[Any], list[Handler]] = {}
        self._resolved: dict[type[Event], tuple[Handler, ...]] = {}

    def add(self, event: type[Event], handler: Handler) -> None:
        self._handlers.setdefault(event, []).append(handler)
        self._resolved.clear()

    def to(self, event: type[Event]) -> tuple[Handler, ...]:
        """Everything that reacts to an event, the most general first."""
        if event not in self._resolved:
            self._resolved[event] = tuple(
                handler
                for cls in reversed(event.__mro__)
                for handler in self._handlers.get(cls, ())
            )
        return self._resolved[event]
