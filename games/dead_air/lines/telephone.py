"""People who ring during the night, and what they want."""

from __future__ import annotations

from engine.api import (
    Entity,
    Line,
    Row,
    Turn,
    World,
    capital,
    command,
    link,
    minutes,
    npc_id,
    passes,
    run,
    strong,
    text,
)
from games.dead_air.board.desk import at_board
from games.dead_air.board.records import Record
from games.dead_air.lines.tonight import Caller, Lines, crew, send_home, tell_studio, tonight
from games.dead_air.shift import Shift, due, elapsed, once
from games.dead_air.signal import Signal

LISTENS = 60
"""How many minutes a caller waits to hear a record."""


def _gone(world: World, caller: Caller) -> bool:
    """Whether the time for this call is over."""
    return bool(caller.until) and any(
        passes(caller.until, world.context(player)) for player in crew(world)
    )


def ring(world: World, lines: Lines) -> None:
    """Drop the callers who have waited long enough, and let the next one ring."""
    if lines.ringing and _given_up(world, lines, lines.ringing):
        tell_studio(world, "The line stops ringing.", "quiet")
        missed = world.content.find(Caller, lines.ringing)
        lines.ringing = ""
        if missed and (told := crew(world)):
            run(missed.missed, world.context(told[0]))
    if lines.holding and _given_up(world, lines, lines.holding):
        name = capital(_name(world, lines.holding))
        tell_studio(world, f"A click, and the dial tone. {name} has rung off.", "quiet")
        send_home(world, lines.holding)
        lines.holding = ""
    if not lines.ringing and not lines.holding:
        _next_call(world, lines)


def _given_up(world: World, lines: Lines, ref: str) -> bool:
    caller = world.content.find(Caller, ref)
    waited = world.minutes_since(lines.since)
    return caller is None or waited > caller.patience or _gone(world, caller)


def _name(world: World, ref: str) -> str:
    caller = world.content.find(Caller, ref)
    return world.name(npc_id(caller.npc)) if caller else "whoever it was"


def _next_call(world: World, lines: Lines) -> None:
    for ref, caller in world.content.all(Caller).items():
        if elapsed(world) < due(minutes(caller.at)) or _gone(world, caller):
            continue
        if once(world, f"caller {ref}"):
            lines.ringing, lines.since = ref, world.tick
            tell_studio(world, f"{caller.ringing} “Pick up the phone” to answer.")
            return


def please(world: World, lines: Lines) -> None:
    """Reward whoever plays what a caller asked for. After an hour the caller stops listening."""
    caller = world.content.find(Caller, lines.asked)
    if caller is None:
        return
    playing = world.content.find(Record, world.part(Signal).record)
    if playing and caller.wants in playing.moods:
        lines.asked = ""
        for player in crew(world):
            run(caller.pleased, world.context(player, world.get(npc_id(caller.npc))))
    elif world.minutes_since(lines.asked_since) > LISTENS:
        lines.asked = ""


@command(
    "phone",
    help="Pick up the line that is ringing.",
    verbs=["pick up the phone", "check the phone", "answer the phone", "answer phone",
           "pick up phone", "pick up",
           "telephone", "answer the call", "answer line"],
    group="On the air",
    details="The caller stays on the line until you “hang up”. “Patch” puts them on the air. "
    "Many want to hear something: play them a record that suits.",
)  # fmt: skip
def phone(turn: Turn) -> None:
    if not at_board(turn):
        return
    world, lines = turn.world, tonight(turn.world)
    caller = world.content.find(Caller, lines.ringing)
    npc = world.get(npc_id(caller.npc)) if caller else None
    held = world.content.find(Caller, lines.holding)
    if caller is None and held:
        name = world.name(npc_id(held.npc))
        words = f"{capital(name)} is still on the line. "
        spans = [text(words), link("Talk", f"talk to {name}"), text(" or ")]
        turn.show(Line("call", [*spans, link("hang up"), text(".")]))
        return
    if caller is None or npc is None:
        turn.tell("You pick it up. A dial tone, and under the dial tone, breathing. It's yours.")
        return
    lines.holding, lines.ringing, lines.since = lines.ringing, "", world.tick
    if caller.wants:
        lines.asked, lines.asked_since = lines.holding, world.tick
    world.move(npc, turn.here.id)
    name = world.name(npc)
    spans = [text("You pick up. "), strong(name), text(" is on the line. ")]
    turn.show(Line("call", [*spans, link("Talk", f"talk to {name}")], "notice"))


@command(
    "hang up",
    help="Put the phone down.",
    verbs=["hang up the phone", "put down the phone", "end the call"],
    group="On the air",
)
def hang_up(turn: Turn) -> None:
    lines = tonight(turn.world)
    if not at_board(turn):
        return
    if not lines.holding:
        turn.tell("Nobody is on the line.")
        return
    send_home(turn.world, lines.holding)
    lines.holding = ""
    turn.tell("You put it down gently. At this hour people can hear that.")


@command(
    "patch",
    help="Put the caller on the air, or take them off it.",
    verbs=["patch them in", "patch through", "patch caller"],
    group="On the air",
    details="A caller on the air is a live voice, so nothing else needs to be playing.",
)
def patch(turn: Turn) -> None:
    lines, signal = tonight(turn.world), turn.world.part(Signal)
    if not at_board(turn):
        return
    caller = turn.world.content.find(Caller, lines.holding)
    if caller is None:
        turn.tell("Nobody is on the line.")
    elif signal.patched:
        signal.patched, signal.quiet_since = "", turn.world.tick
        turn.tell("You pull the patch. It's only the two of you again.")
    else:
        signal.patched = npc_id(caller.npc)
        turn.tell("You push the cord home. They're on the air now.", "notice")


def rows(world: World, player: Entity) -> list[Row]:
    if not world.part(Shift).running:
        return []
    lines = tonight(world)
    caller = world.content.find(Caller, lines.holding or lines.ringing)
    if caller is None:
        return []
    if lines.ringing:
        return [Row("Line one", (text("Ringing. "), link("Pick up", "phone")))]
    name = world.name(npc_id(caller.npc))
    spans = (text(f"{name}. "), link("Patch", "patch"), text(" or "), link("hang up", "hang up"))
    return [Row("Line one", spans)]
