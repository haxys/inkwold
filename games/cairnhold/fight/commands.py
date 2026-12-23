"""What someone in a fight can type."""

from __future__ import annotations

from engine.api import Refused, Turn, begin_task, command, level, number, shift, task_of
from games.cairnhold.fight.blows import COST, SHOVE, press_on
from games.cairnhold.fight.bouts import MOVES
from games.cairnhold.fight.events import Squared
from games.cairnhold.fight.sides import pick
from games.cairnhold.shadow import hidden_from
from games.cairnhold.vitals.fights import Fight, holder_of
from games.cairnhold.vitals.gauges import STAMINA

READY = 12
"""How long a guard is kept up for a blow that doesn't come."""
LONGER = 4
"""Seconds added to the warning of a blow for whoever asks for more time."""


def _be_free(turn: Turn) -> None:
    if holder := holder_of(turn.world, turn.player):
        raise Refused(f"The {turn.world.name(holder)} has hold of you. “Struggle” to get loose.")


def _spend(turn: Turn, what: str) -> None:
    cost = max(1, COST[what] - number(turn.world, turn.player, f"{what}_ease"))
    if level(turn.world, turn.player, STAMINA) < cost:
        raise Refused("You haven't the breath for it. Give it a moment.")
    shift(turn.world, turn.player, STAMINA, -cost)


@command(
    "attack",
    "",
    "{who:character}",
    help="Fight something. You keep at it until it falls or you do something else.",
    verbs=["fight", "hit", "strike", "kill", "swing at", "stab", "punch"],
    group="Fighting",
    details="Each swing takes three seconds and a little Stamina. “Stop” or walk away to leave "
    "off. People can fight each other only in the ring.",
)
def attack(turn: Turn) -> None:
    _be_free(turn)
    world, player, target = turn.world, turn.player, pick(turn)
    fight, task = player.need(Fight), task_of(world, player)
    if fight.target == target.id and task and task.name == "swing":
        turn.tell("You are already going at it as fast as you can.", "quiet")
        return
    fight.target, fight.guard = target.id, ""
    if not hidden_from(player, target):
        fight.hot = world.tick
    press_on(world, player)
    unseen = (player.id,) if hidden_from(player, target) else None
    world.emit(
        Squared(actor=player.id, place=turn.here.id, how="attack", target=target.id, to=unseen)
    )


def _swing_so(turn: Turn, how: str) -> None:
    """Choose how the next swing at somebody will be, and start it now."""
    _be_free(turn)
    world, player, target = turn.world, turn.player, pick(turn)
    if target.kind != "player":
        raise Refused("That is for people. A creature doesn't care how you meant it.")
    fight = player.need(Fight)
    if fight.target == target.id and fight.move == how:
        turn.tell("It is already on its way.", "quiet")
        return
    need = COST["swing"] + MOVES[how].cost
    if level(world, player, STAMINA) < need:
        raise Refused("You haven't the breath for it. Give it a moment.")
    fight.target, fight.guard, fight.move, fight.hot = target.id, "", how, world.tick
    press_on(world, player)


@command(
    "heavy",
    "",
    "{who:character}",
    help="In the ring, swing hard. No guard will stop it, but a shove will.",
    verbs=["heave", "heavy swing", "heavy blow"],
    group="Fighting",
    details="It takes more Stamina, and hits much harder. You go back to quick cuts afterwards.",
)
def heavy(turn: Turn) -> None:
    _swing_so(turn, "heavy")


@command(
    "feint",
    "",
    "{who:character}",
    help="In the ring, look as if you will swing hard, and then don't.",
    verbs=["fake", "bluff"],
    group="Fighting",
    details="It looks heavy until it lands, so a shove gets them nowhere. A guard does stop it.",
)
def feint(turn: Turn) -> None:
    _swing_so(turn, "feint")


def _ready(turn: Turn, how: str) -> None:
    _be_free(turn)
    world, player = turn.world, turn.player
    fight = player.need(Fight)
    if fight.guard == how:
        turn.tell("You are as ready as you can be.", "quiet")
        return
    _spend(turn, how)
    fight.guard, fight.move = how, ""
    begin_task(world, player, "ready", READY, doing="waiting for the blow")
    world.emit(Squared(actor=player.id, place=turn.here.id, how=how))


@command(
    "block",
    help="Get your guard up for the next blow.",
    verbs=["guard", "parry", "defend", "raise guard", "raise shield"],
    group="Fighting",
    details="It stops most of a blow that can be blocked, and leaves whoever threw it open. You go "
    "back to attacking afterwards.",
)
def block(turn: Turn) -> None:
    _ready(turn, "block")


@command(
    "dodge",
    help="Get out of the way of the next blow.",
    verbs=["step aside", "sidestep", "duck", "evade", "roll"],
    group="Fighting",
    details="It avoids anything, but takes more out of you than a block and gives you no opening.",
)
def dodge(turn: Turn) -> None:
    _ready(turn, "dodge")


def act(turn: Turn, name: str, ticks: int, doing: str) -> None:
    target = pick(turn)
    turn.player.need(Fight).guard = turn.player.need(Fight).move = ""
    turn.player.need(Fight).hot = turn.world.tick
    begin_task(turn.world, turn.player, name, ticks, {"target": target.id}, doing)


@command(
    "more time",
    help="Have four more seconds to answer each blow.",
    verbs=["slower", "slower fights", "i need more time", "too fast"],
    group="Fighting",
    details="Creatures rest less in between, so a fight is as hard as ever. "
    "“Usual time” goes back.",
)
def more_time(turn: Turn) -> None:
    turn.player.need(Fight).longer = LONGER
    turn.tell("You will have about ten seconds to answer a blow. “Usual time” goes back to six.")


@command(
    "usual time",
    help="Go back to six seconds to answer each blow.",
    verbs=["less time", "faster", "faster fights", "normal time"],
    group="Fighting",
)
def usual_time(turn: Turn) -> None:
    turn.player.need(Fight).longer = 0
    turn.tell("You will have about six seconds to answer a blow.")


@command(
    "shove",
    "",
    "{who:character}",
    help="Knock something off its stride before its blow lands.",
    verbs=["bash", "shield bash", "push", "kick", "barge"],
    group="Fighting",
    details="It is quick, and it works on slow, gathered attacks. Something already moving won't "
    "notice. Against another player it breaks a raised guard.",
)
def shove(turn: Turn) -> None:
    _be_free(turn)
    pick(turn)
    _spend(turn, "shove")
    act(turn, "shove", SHOVE, "throwing their weight forward")
