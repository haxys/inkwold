"""Who may touch the board, and from where."""

from __future__ import annotations

from engine.api import Turn
from games.dead_air.shift import is_crew

STUDIO = "station.studio"


def at_board(turn: Turn) -> bool:
    """Check that someone is on shift and in the studio, and tell them if not."""
    if not is_crew(turn.world, turn.player):
        turn.tell("You aren't on shift. The log is on the desk in the lobby: “sign in”.")
        return False
    if turn.here.proto != STUDIO:
        turn.tell("The board is in the studio.")
        return False
    return True
