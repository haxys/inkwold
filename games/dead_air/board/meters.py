"""What the board shows."""

from __future__ import annotations

from engine.api import Entity, Line, Row, Turn, World, command, link, text
from games.dead_air.board.records import Record
from games.dead_air.shift import Shift
from games.dead_air.signal import Signal, quiet_for, sounding


def rows(world: World, player: Entity) -> list[Row]:
    shift = world.part(Shift)
    if not shift.running:
        return [Row("Shift", (text("Nobody is on. "), link("Sign in", "sign in")))]
    signal = world.part(Signal)
    record = world.content.find(Record, signal.record)
    cued = world.content.find(Record, signal.cued)
    made = []
    if record:
        left = max(0, -world.minutes_since(signal.record_ends))
        gauge = min(1.0, left / record.minutes)
        made.append(Row("On air", (text(f"{record.title}, {left} min left"),), gauge))
    elif sounding(world):
        made.append(Row("On air", (text("A live voice"),)))
    else:
        made.append(Row("On air", (text(f"Dead air, {quiet_for(world)} min"),)))
    made.append(Row("Cued", (text(cued.title if cued else "Nothing"),)))
    made.append(Row("Mic", (link("Open" if signal.open_mic else "Closed", "mic"),)))
    made.append(Row("Signal", (text(_reading(signal.strength)),), signal.strength / 100))
    return made


def _reading(strength: float) -> str:
    marks = ((15, "Clean"), (35, "A breath under it"), (60, "Somebody there"), (85, "Speaking"))
    return next((words for mark, words in marks if strength < mark), "Not yours any more")


@command(
    "board",
    help="Read the meters: what's playing, what's cued, and how clean the signal is.",
    verbs=["meters", "the board", "status"],
    group="On the air",
)
def board(turn: Turn) -> None:
    for row in rows(turn.world, turn.player):
        turn.show(Line("meter", [text(f"{row.label}: "), *row.spans]))
