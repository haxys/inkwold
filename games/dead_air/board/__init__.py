"""The board: cueing records, playing them, and opening the microphone."""

from __future__ import annotations

from engine.api import ContentType, Game, Panel, Said
from games.dead_air.board.meters import board, rows
from games.dead_air.board.microphone import mic, overhear
from games.dead_air.board.records import RECORD, Record, air_, cue, lift, turn_side
from games.dead_air.board.rules import Air, OnAir, Push, SignalAt
from games.dead_air.signal import Aired, Signal, narrate


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "record",
            Record,
            "records.yaml",
            "Something to play: an album side, or a reel of tape.",
            "item: {item}\ntitle: Slow River\nminutes: 20\nsound: A guitar, taking its time.\n",
        )
    )
    game.add_component("signal", Signal)
    game.add_event(Aired, narrate)
    game.add_slot(RECORD)
    for item in (cue, air_, lift, mic, board):
        game.add_command(item)
    game.on(Said, overhear)
    game.add_system("turntable", turn_side)
    game.add_condition("signal", SignalAt)
    game.add_condition("on_air", OnAir)
    game.add_effect("push", Push)
    game.add_effect("air", Air)
    game.add_panel(Panel("board", "The board", rows, order=10))
    game.add_mechanic("on_the_air", "Records and voices keep the air alive.")
    game.add_mechanic("signal", "Silence lets something in, and it has things to say.")
