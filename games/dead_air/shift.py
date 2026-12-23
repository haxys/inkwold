"""The overnight shift: from ten to midnight until six, and how it ends.

Anyone who signs the log joins the crew. The first to sign starts the night, whatever time
it was. The night has one ending, shared by everyone on the crew.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import Field

from engine.api import (
    Announced,
    Component,
    Condition,
    Effect,
    Entity,
    Game,
    Journal,
    RuleContext,
    Turn,
    World,
    command,
)
from games.dead_air.signal import FLOOR_PER_HOUR, LIMIT, Signal, air, pass_minute

STARTS = 23 * 60 + 50
ENDS = 6 * 60
GRACE = 30
"""How many minutes late a night can start without waiting a day for the next."""
QUEST = "station.shift"
SIGNING_ROOM = "station.lobby"
PER_NIGHT = "tonight_"
"""World variables with this prefix are forgotten when a new night begins."""


@dataclass(slots=True)
class Shift(Component):
    running: bool = False
    number: int = 0
    began: int = 0
    crew: list[str] = field(default_factory=list)
    ending: str = ""
    done: list[str] = field(default_factory=list)
    """Calls, bulletins and whispers that have had their turn tonight."""


def elapsed(world: World) -> int:
    """Minutes into the shift."""
    return world.minutes_since(world.part(Shift).began)


def due(at: int) -> int:
    """Minutes into the shift at which a time of day comes round."""
    return (at - STARTS) % 1440


def once(world: World, what: str) -> bool:
    """True the first time tonight that something is asked for."""
    done = world.part(Shift).done
    if what in done:
        return False
    done.append(what)
    return True


def start(world: World) -> None:
    shift = world.part(Shift)
    number = shift.number + 1
    late = (world.minute_of_day - STARTS) % 1440
    if late > GRACE:
        world.turn_clock(STARTS)
        late = 0
    began = world.tick - world.ticks(late)
    world.state.put(Shift(running=True, number=number, began=began))
    world.state.put(
        Signal(
            strength=8.0, record="", quiet_since=world.tick, voice_until=world.tick + world.ticks(4)
        )
    )
    for name in [n for n in world.state.vars if n.startswith(PER_NIGHT)]:
        del world.state.vars[name]


def finish(world: World, ending: str) -> None:
    """End the night. The first ending to happen is the one that counts."""
    shift = world.part(Shift)
    if not shift.running:
        return
    shift.running = False
    shift.ending = ending
    world.set_var(world.state, "tonight_ending", ending)
    board = world.part(Signal)
    board.record = board.cued = board.patched = ""
    board.open_mic = False
    board.strength = 0.0
    if ending != "cut":
        world.turn_clock(ENDS)  # Whatever ends it at the desk, the night is over.


def run_shift(world: World) -> None:
    shift = world.part(Shift)
    if not shift.running:
        return
    board = world.part(Signal)
    pass_minute(world, floor=FLOOR_PER_HOUR * elapsed(world) / 60)
    if board.strength >= LIMIT:
        finish(world, "dead air")
    elif elapsed(world) >= due(ENDS):
        finish(world, "held")
    elif world.minute % 60 == 0 and once(world, f"hour {world.clock}"):
        air(world, "record", f"A chime. It is {world.clock} at Station Eleven-Ninety, Harrow.")


@command(
    "sign in",
    help="Sign the log and go on shift.",
    verbs=["sign the log", "sign log", "sign", "sign the book"],
    group="The shift",
    details="The log is on the lobby desk. The night starts when the first person signs, and "
    "others can join it until it ends. Afterwards, sign again for another night.",
)
def sign_in(turn: Turn) -> None:
    world, player = turn.world, turn.player
    shift = world.part(Shift)
    if turn.here.proto != SIGNING_ROOM:
        turn.tell("The log is on the desk in the lobby.")
        return
    if shift.running and player.id in shift.crew:
        turn.tell("You've signed. It's your handwriting, and it's still wet.")
        return
    if not shift.running:
        start(world)
        shift = world.part(Shift)
        world.emit(Announced(words="Somewhere down the hall, a relay closes.", place=turn.here.id))
    shift.crew.append(player.id)
    quests = player.need(Journal).quests
    if QUEST in quests and quests[QUEST].ending:
        del quests[QUEST]  # Every night is told afresh.
    world.set_var(player, "signed_in", shift.number)
    turn.tell(f"You sign, and put the time: {world.clock}. The next box says OUT.", "notice")


class OnShift(Condition):
    """A shift is running. With ``after``, at least that many minutes of it have gone."""

    after: int = Field(default=0, ge=0)
    """How many minutes into the night, at least."""
    crew: bool = Field(default=True, description="Whether the player must have signed in.")

    def test(self, ctx: RuleContext) -> bool:
        shift = ctx.world.part(Shift)
        signed = ctx.actor is not None and ctx.actor.id in shift.crew
        return shift.running and elapsed(ctx.world) >= self.after and (signed or not self.crew)


class NightEnded(Condition):
    """The night this player worked ended a certain way."""

    ending: str
    """How it ended."""

    def test(self, ctx: RuleContext) -> bool:
        shift = ctx.world.part(Shift)
        signed = ctx.actor is not None and ctx.actor.id in shift.crew
        return signed and not shift.running and shift.ending == self.ending


class EndNight(Effect):
    """The night is over, for everyone on the crew."""

    ending: str
    """How it ends."""

    def worldwide(self) -> bool:
        return True

    def apply(self, ctx: RuleContext) -> None:
        finish(ctx.world, self.ending)


def is_crew(world: World, player: Entity) -> bool:
    shift = world.part(Shift)
    return shift.running and player.id in shift.crew


def install(game: Game) -> None:
    game.add_component("shift", Shift)
    game.add_command(sign_in)
    game.add_system("shift", run_shift)
    game.add_condition("on_shift", OnShift)
    game.add_condition("night_ended", NightEnded)
    game.add_effect("end_night", EndNight)
    game.add_mechanic("shift", "A night runs from ten to midnight until six, and ends one way.")
