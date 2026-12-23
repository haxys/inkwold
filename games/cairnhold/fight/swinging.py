"""Moves that take time: swinging, waiting behind a guard, and shoving."""

from __future__ import annotations

from typing import Any

from engine.api import Entity, World, level, number, shift
from games.cairnhold.afflictions import envenom
from games.cairnhold.fight.blows import (
    COST,
    Attack,
    more_shoves,
    opponent,
    press_on,
    strike,
    unbalance,
)
from games.cairnhold.fight.bouts import CUT, MOVES, Move
from games.cairnhold.fight.events import Shoved
from games.cairnhold.shadow import take_unawares
from games.cairnhold.skills.growing import practise
from games.cairnhold.vitals.creatures import foe_of
from games.cairnhold.vitals.falling import hurt
from games.cairnhold.vitals.fights import ARMS, GUARD, SHADOW, Fight
from games.cairnhold.vitals.gauges import HEALTH, STAMINA

FISTS = 4


def swing(world: World, who: Entity, data: dict[str, Any]) -> None:
    """Land the swing someone has been bringing round, and start the next."""
    fight, target = who.need(Fight), opponent(world, who)
    if target is None:
        fight.target = ""
        return
    move = MOVES[fight.move or CUT] if target.kind == "player" else MOVES[CUT]
    fight.move = ""
    cost = max(1, COST["swing"] - number(world, who, "swing_ease")) + move.cost
    tired = level(world, who, STAMINA) < cost
    shift(world, who, STAMINA, -cost)
    attack = _bring_down(world, who, target, move, 0.5 if tired else 1)
    done = strike(world, who, target, attack)
    practise(world, who, ARMS, done / 4)
    if done:
        _follow_with(world, who, target, done)
    if tired:
        world.tell(who, "Your arms are lead. Rest a moment, or you will only bruise it.", "quiet")
    if world.get(target.id) and fight.target == target.id:
        press_on(world, who)
    else:
        fight.target = ""


def _bring_down(world: World, who: Entity, target: Entity, move: Move, effort: float) -> Attack:
    """What someone's swing amounts to, with what they hold and what they know."""
    power = max(FISTS, number(world, who, "power"))
    force = power * (1 + number(world, who, "arms") / 100) * effort * move.force
    if first := take_unawares(world, who, target):
        force *= first
        practise(world, who, SHADOW, 6 + force / 4)
        return Attack(force, "take", unseen=True)
    return Attack(force, "strike" if power > FISTS else "punch", block=move.block, shove=move.shove)


def _follow_with(world: World, who: Entity, target: Entity, done: int) -> None:
    """What a weapon does besides its edge: burn, poison, feed its holder, or carry on through."""
    if (leech := number(world, who, "leech")) > 0:
        shift(world, who, HEALTH, done * leech / 100)
    if world.get(target.id) and (fire := number(world, who, "fire")) > 0:
        _burn(world, who, target, fire)
    if world.get(target.id):
        envenom(world, who, target)
    if (cleave := number(world, who, "cleave")) > 0:
        others = (e for e in world.around(who) if e is not target and foe_of(world, e))
        if other := next((e for e in others if e.need(Fight).target == who.id), None):
            strike(world, who, other, Attack(done * cleave / 100, "catch"))


def _burn(world: World, who: Entity, target: Entity, fire: float) -> None:
    foe = foe_of(world, target)
    if burn := round(fire * (foe.burns if foe else 1)):
        world.tell(who, f"It burns for {burn} more.", "quiet")
        hurt(world, target, burn, who)


def lower(world: World, who: Entity, data: dict[str, Any]) -> None:
    """A guard nobody tested comes down again."""
    who.need(Fight).guard = ""
    world.tell(who, "Nothing comes, and you ease off.", "quiet")
    press_on(world, who)


def land_shove(world: World, who: Entity, data: dict[str, Any]) -> None:
    target = world.get(str(data["target"]))
    if target is None or target.place != who.place:
        return
    worked = unbalance(world, who, target)
    more = more_shoves(world, target)
    who.need(Fight).hot = world.tick
    practise(world, who, GUARD, 5 if worked else 1)
    world.emit(Shoved(actor=who.id, target=target.id, place=who.place, worked=worked, more=more))
    who.need(Fight).target = target.id
    press_on(world, who)


def broken(world: World, who: Entity, data: dict[str, Any]) -> None:
    """Walking off, or being told to stop, ends their part in it."""
    fight = who.need(Fight)
    fight.target = fight.guard = fight.move = ""
