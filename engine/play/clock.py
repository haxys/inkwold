"""The hours, for whatever keeps them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.world.events import Hour
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


def strike(world: World) -> None:
    """Announce each new hour to systems that care."""
    if world.minute % 60 == 0 and world.tick % world.game.settings.ticks_per_minute == 0:
        world.emit(Hour(hour=world.minute_of_day // 60, day=world.day))


def install(game: Game) -> None:
    game.add_system("clock", strike)
