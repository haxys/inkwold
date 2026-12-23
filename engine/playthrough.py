"""A game's own script: what a player types, and what they should read. ``check`` plays it."""

from __future__ import annotations

from pathlib import Path

from engine.content.contentset import ContentSet
from engine.game import Game
from engine.inputs import Join, Say, Tick
from engine.simulation import Simulation
from engine.world.names import player_id

NAME = "playthrough.txt"
SETTLE = 6
"""Ticks for everyone to get to where their routine has them."""


def play(path: Path, game: Game, content: ContentSet) -> list[str]:
    """Type a script into a new world. Returns what went wrong, with the line it went wrong at."""
    simulation, player = Simulation(game, content), player_id("Tester")
    simulation.apply(Join(name="Tester"))
    for _ in range(SETTLE):
        simulation.apply(Tick())
    wrong, typed, read = [], "", ""
    for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if line.startswith(">"):
            typed = line[1:].strip()
            heard = simulation.apply(Say(player=player, text=typed))
            read = "\n".join(d.line.plain for d in heard if d.to == player)
        elif (wanted := line.strip()) and not line.startswith("#") and wanted not in read:
            answer = " / ".join(read.splitlines()) or "nothing"
            wrong.append(f"{path}:{number}: “{typed}” should say “{wanted}”. It said: {answer}")
    return wrong
