"""Your world. This file names it, says where players begin, and plugs in its own rules."""

from pathlib import Path

from engine.api import Game, Settings
from games._starter import rules

game = Game(
    "_starter",
    "A New World",
    Path(__file__).parent / "content",
    Settings(
        start_room="start.clearing",
        tagline="Two rooms, one person, and whatever you do next.",
        welcome="The path stops here. Somebody has kept the grass short.",
    ),
)
rules.install(game)
