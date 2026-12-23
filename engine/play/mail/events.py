"""What others see of the mail."""

from __future__ import annotations

from dataclasses import dataclass

from engine.play.view import View
from engine.text import Line
from engine.world.events import Event


@dataclass(frozen=True, slots=True, kw_only=True)
class Posted(Event):
    """Someone sent a parcel. Only that is seen, and not what or to whom."""

    kind = "posted"
    receiver: str
    """The id of the player it is for."""


def narrate(event: Posted, view: View) -> Line | None:
    return None if view.is_reader(event.actor) else view.line(event, "{actor send} a parcel.")
