"""A game's fixed choices."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Settings:
    """A game's fixed choices."""

    start_room: str
    tagline: str = ""
    welcome: str = ""
    opening_minute: int = 7 * 60
    ticks_per_minute: int = 1
    """How many ticks a minute of the world lasts. With more, days are longer and nothing people
    do takes any longer."""
    seconds_per_tick: float = 1.0
    capacity: int = 12
    """How much a character can carry, in the same measure as an item's ``bulk``."""
    capacity_unit: str = ""
    """What ``bulk`` is counted in, as players read it, such as *lb*. Empty shows bare numbers."""
    characters: int = 5
    """How many characters one person may have on one password."""
    memory_capacity: int = 40
    """Claims an NPC keeps before forgetting the weakest."""
    theme: dict[str, str] = field(default_factory=dict)
    """Colour and type tokens for clients. See docs/make-a-game.md."""
