"""Dead Air: one night alone at a small-town radio station, with something on the signal."""

from __future__ import annotations

from pathlib import Path

from engine.api import Game, Settings
from games.dead_air import board, lines, shift

game = Game(
    "dead_air",
    "Dead Air",
    Path(__file__).parent / "content",
    Settings(
        start_room="station.lot",
        tagline="Overnight, 1190 on your dial. Don't let it go quiet.",
        welcome=(
            "It is raining in Harrow. You have the overnight at Station Eleven-Ninety, ten to "
            "midnight until six, by yourself. The last person who had it left a note that "
            "says: keep talking."
        ),
        opening_minute=23 * 60 + 40,
        seconds_per_tick=2.0,
        capacity_unit="lb",
        theme={"motif": "meter", "level": "board/Signal"},
    ),
)
# The shift moves the clock on before the turntable and the telephone look at it.
for part in (shift, board, lines):
    part.install(game)
