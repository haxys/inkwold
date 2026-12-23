"""Going unseen: creeping past things, and striking before they know."""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import (
    Component,
    Entity,
    Game,
    Panel,
    Refused,
    Row,
    Turn,
    World,
    command,
    interrupt,
    level,
    number,
    shift,
    task_of,
    text,
)
from games.cairnhold.skills.growing import practise
from games.cairnhold.vitals.fights import SHADOW, Fight, Hurt, fighting
from games.cairnhold.vitals.gauges import STAMINA

SURE, LEAST = 22, 3
"""The chance in 100, each second, that something notices a clumsy creeper, and a perfect one."""
VANISH_COST = 25
UNAWARES = 2.0


@dataclass(slots=True)
class Creeping(Component):
    """Someone is keeping out of sight."""

    on: bool = False


def creeping(who: Entity) -> bool:
    state = who.get(Creeping)
    return state is not None and state.on


def hidden_from(who: Entity, watcher: Entity) -> bool:
    """Whether someone is keeping out of sight of a creature that has not noticed them."""
    seen = watcher.get(Fight)
    return creeping(who) and not (seen and who.id in seen.noticed)


def sees(world: World, watcher: Entity, who: Entity) -> bool:
    """Whether a creature knows someone is there. Asked each second, it has a chance to find out."""
    if not hidden_from(who, watcher):
        return True
    chance = max(LEAST, SURE * (1 - number(world, who, "stealth") / 100))
    if world.rng.randrange(100) < chance:
        return True
    practise(world, who, SHADOW, 0.6)
    return False


def take_unawares(world: World, who: Entity, target: Entity) -> float:
    """How many times harder a blow lands for coming from nowhere. 0 if it doesn't.

    Either way they are in plain sight from here on.
    """
    unseen = target.kind == "npc" and hidden_from(who, target)
    if creeping(who):
        who.need(Creeping).on = False
    if not unseen:
        return 0
    target.need(Fight).noticed[who.id] = world.tick
    return UNAWARES + number(world, who, "ambush")


@command(
    "sneak",
    help="Keep out of sight. Something that hasn't seen you can't be ready for you.",
    verbs=["hide", "creep", "crouch"],
    group="Fighting",
    details="Your first blow from hiding lands at least twice as hard. The better your Shadow, the "
    "longer before anything notices. You go on until you attack or “stand up”.",
)
def sneak(turn: Turn) -> None:
    world, player = turn.world, turn.player
    state = player.need(Creeping)
    if fighting(world, player) and _watched(world, player):
        _vanish(turn)
    elif state.on:
        near = world.around(player)
        if any(e.kind == "npc" and e.get(Fight) and not hidden_from(player, e) for e in near):
            raise Refused("You are keeping low, but something here has seen you already.")
        raise Refused("You are keeping low and quiet already. “Stand up” when you have had enough.")
    state.on = True
    turn.tell("You keep low and quiet.")


@command(
    "stand up",
    help="Stop keeping out of sight.",
    verbs=["stop sneaking", "unsneak", "stop hiding", "stand"],
    group="Fighting",
)
def stand(turn: Turn) -> None:
    state = turn.player.need(Creeping)
    turn.tell("You straighten up." if state.on else "You are standing.")
    state.on = False


def _watched(world: World, who: Entity) -> bool:
    """Whether anything here is still fighting someone."""
    fights = [e.get(Fight) for e in world.around(who)]
    return any(fight and fight.target == who.id for fight in fights)


def _vanish(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if not number(world, player, "vanish"):
        raise Refused("Not while it is looking straight at you.")
    if level(world, player, STAMINA) < VANISH_COST:
        raise Refused("You haven't the breath to slip away.")
    shift(world, player, STAMINA, -VANISH_COST)
    if task_of(world, player):
        interrupt(world, player)
    for creature in world.around(player):
        fight, hurt = creature.get(Fight), creature.get(Hurt)
        if creature.kind != "npc" or fight is None:
            continue
        fight.noticed.pop(player.id, None)
        if fight.target == player.id:
            fight.target = ""
            interrupt(world, creature)
        if hurt:
            hurt.by.pop(player.id, None)
    player.need(Fight).hot = -100


def _look(world: World, viewer: Entity, who: Entity) -> str:
    if viewer is who and creeping(who):
        return "You are keeping out of sight."
    return ""


def _rows(world: World, player: Entity) -> list[Row]:
    if not creeping(player):
        return []
    near = [e for e in world.around(player) if e.kind == "npc" and e.get(Fight)]
    seen = any(not hidden_from(player, e) for e in near)
    return [Row("Creeping", (text("something has seen you" if seen else "unseen"),))]


def install(game: Game) -> None:
    game.add_component("creeping", Creeping)
    game.add_command(sneak)
    game.add_command(stand)
    game.add_describer(_look)
    game.add_panel(Panel("creeping", "Creeping", _rows, order=3, pinned=True))
    game.add_mechanic("sneaking", "What hasn't seen you can't be ready for you.")
