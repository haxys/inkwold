"""The telephone, the teletype, and what speaks when nobody else does."""

from __future__ import annotations

from engine.api import ContentType, Game, Panel, World
from games.dead_air.lines.telephone import hang_up, patch, phone, please, ring, rows
from games.dead_air.lines.teletype import STRIP, Bulletin, broadcast, print_strips, wire
from games.dead_air.lines.tonight import Caller, Lines, send_home, tonight
from games.dead_air.lines.whispers import Whisper, whisper
from games.dead_air.shift import Shift


def work_lines(world: World) -> None:
    """Everything that comes in during a minute of the night, in the order it is looked at."""
    lines = tonight(world)
    if not world.part(Shift).running:
        if lines.holding or lines.ringing:
            send_home(world, lines.holding)
            lines.holding = lines.ringing = ""
        return
    ring(world, lines)
    please(world, lines)
    print_strips(world, lines)
    whisper(world, lines)


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "caller", Caller, "callers.yaml", "Somebody who rings the station at night.",
            'npc: {npc}\nat: "02:00"\nringing: Line one lights up.\n',
        )
    )  # fmt: skip
    game.add_content_type(
        ContentType(
            "bulletin", Bulletin, "bulletins.yaml", "A strip of news off the teletype.",
            'title: Lost dog\nat: "01:30"\ntext: A brown dog has been found on Mill Street.\n',
        )
    )  # fmt: skip
    game.add_content_type(
        ContentType(
            "whisper", Whisper, "whispers.yaml", "Something said on the signal by nobody.",
            "strength: 30\nwords: Is this still going out?\n",
        )
    )  # fmt: skip
    game.add_component("lines", Lines)
    game.add_slot(STRIP)
    for item in (phone, hang_up, patch, wire, broadcast):
        game.add_command(item)
    game.add_system("lines", work_lines)
    game.add_panel(Panel("telephone", "Telephone", rows, order=20))
    game.add_mechanic("telephone", "People ring in, want things, and know things.")
    game.add_mechanic("teletype", "News arrives, and some of it is very late.")
