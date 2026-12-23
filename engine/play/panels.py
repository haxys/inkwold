"""Standing information about a player or the world, shown beside the story."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from engine.text import Span
from engine.world.entity import Entity

if TYPE_CHECKING:
    from engine.world.world import World


@dataclass(frozen=True, slots=True)
class Row:
    """One line of a panel: a label, a value, and optionally a gauge from 0 to 1."""

    label: str
    spans: tuple[Span, ...] = ()
    gauge: float | None = None


@dataclass(frozen=True, slots=True)
class Panel:
    """A block of standing information about the player or the world."""

    id: str
    title: str
    rows: Callable[[World, Entity], list[Row]]
    order: int = 50
    pinned: bool = False
    """Keep it in sight above where players type, on phones too. For a row or three."""
