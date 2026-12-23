"""Health, Stamina and Ember: how far each goes, and how it comes back."""

from __future__ import annotations

from engine.api import Entity, Gauge, Row, Turn, World, command, level, most, number, text
from games.cairnhold.vitals.creatures import foe_of
from games.cairnhold.vitals.fights import fighting

HEALTH, STAMINA, EMBER = "health", "stamina", "ember"

FULL = 100


def _most_health(world: World, who: Entity) -> float:
    foe = foe_of(world, who)
    return foe.health if foe else _most(world, who, HEALTH)


def _most(world: World, who: Entity, name: str) -> float:
    """How far one of a player's gauges goes. Others have only the Health they are given."""
    return number(world, who, name, FULL) if who.kind == "player" else 0


GAUGES = (
    Gauge(
        HEALTH,
        "Health",
        _most_health,
        lambda world, who: number(world, who, "mending", 0 if fighting(world, who) else 1),
    ),
    Gauge(
        STAMINA,
        "Stamina",
        lambda world, who: _most(world, who, STAMINA),
        lambda world, who: number(world, who, "breath", 1.5 if fighting(world, who) else 5),
    ),
    Gauge(
        EMBER,
        "Ember",
        lambda world, who: _most(world, who, EMBER),
        lambda world, who: number(world, who, "ember_flow", 1.2 if fighting(world, who) else 2.5),
    ),
)
"""What each is, how far it goes, and how much of it comes back each second."""


def rows(world: World, player: Entity) -> list[Row]:
    rows = []
    for gauge in GAUGES:
        now, full = level(world, player, gauge.name), most(world, player, gauge.name)
        share = now / full if full else 0
        rows.append(Row(gauge.label, (text(f"{now:.0f} of {full:.0f}"),), share))
    return rows


@command(
    "rest",
    help="Catch your breath, and see how you are.",
    verbs=["sleep", "sit", "sit down", "take a rest", "health", "how am i"],
    group="Fighting",
    details="Health, Stamina and Ember come back by themselves. Health waits until nothing is "
    "fighting you.",
)
def rest(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if fighting(world, player):
        turn.warn("Not now. Something is trying to kill you.")
        return
    now = {
        gauge.label: (int(level(world, player, gauge.name)), int(most(world, player, gauge.name)))
        for gauge in GAUGES
    }
    if all(a >= b for a, b in now.values()):
        turn.tell("You sit for a moment. There is nothing wrong with you that sitting would mend.")
        return
    turn.tell("You sit, and it all starts to come back.")
    turn.tell(", ".join(f"{name} {a} of {b}" for name, (a, b) in now.items()) + ".", "quiet")
