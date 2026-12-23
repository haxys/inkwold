"""A blow: what it does, and what whoever it lands on had ready for it."""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import Entity, World, begin_task, interrupt, level, most, number, task_of
from games.cairnhold.fight.bouts import CUT, MOVES, pace, wind_up
from games.cairnhold.fight.events import Struck
from games.cairnhold.fight.sides import may_harm
from games.cairnhold.skills.growing import practise
from games.cairnhold.vitals.creatures import Blow, foe_of
from games.cairnhold.vitals.falling import hurt
from games.cairnhold.vitals.fights import GUARD, SHADOW, Fight, fighting, holder_of
from games.cairnhold.vitals.gauges import HEALTH

COST = {"swing": 5, "block": 6, "dodge": 14, "shove": 12}
"""What each takes in Stamina."""
OFF_BALANCE, IN_THE_RING = 5, 7
"""Seconds someone is open after being blocked or shoved, and how long if a person did it, whose
own swing takes that long to come round."""


def armour_of(world: World, who: Entity) -> float:
    foe = foe_of(world, who)
    return number(world, who, "armour", foe.armour if foe else 0)


@dataclass(frozen=True, slots=True)
class Attack:
    """A blow on its way: how hard it is, and what would be an answer to it."""

    force: float
    verb: str
    block: bool = True
    """Whether a raised guard stops it."""
    shove: bool = False
    """Whether a shove would have put them off it."""
    ember: bool = False
    """Whether it goes past armour."""
    unseen: bool = False
    """Whether nobody could have been ready for it."""

    @property
    def answer(self) -> str:
        """What would have stopped it."""
        return "shove" if self.shove else "block" if self.block else "dodge"


def strike(world: World, who: Entity, target: Entity, attack: Attack) -> int:
    """Bring a blow down on someone, who may have an answer ready. Returns the harm done."""
    theirs = target.need(Fight)
    for each in (who, target):
        _join(world, each)
    harm = attack.force * world.rng.uniform(0.85, 1.15)
    harm = _met(world, who, target, harm, ember=attack.ember)
    guard = "" if attack.unseen else theirs.guard
    how, share = _answered(world, target, guard, attack)
    harm *= share
    if how == "blocked" or (how == "dodged" and number(world, target, "sidestep")):
        _open(world, who, target)
    whole = max(1, round(harm)) if harm >= 0.5 else 0
    place = world.where(target)  # They may be on their way out.
    taught = how == "hit" and target.kind == "player" and not attack.unseen
    world.emit(
        Struck(
            actor=who.id,
            target=target.id,
            place=place.id if place else None,
            verb=attack.verb,
            harm=whole,
            how=how,
            lesson=attack.answer if taught else "",
        )
    )
    _learn_from(world, target, how, attack.force)
    back = number(world, target, "riposte") if how == "blocked" else 0
    if whole:
        hurt(world, target, whole, who)
    if guard and world.get(target.id) and theirs.guard:
        theirs.guard = ""
        press_on(world, target)
    if back and world.get(who.id) and who.place == target.place:
        world.tell(target, f"You catch {the(world, who)} with the edge as it draws back.")
        hurt(world, who, round(back), target)
    return whole


def _join(world: World, who: Entity) -> None:
    """Count someone as in a fight from now."""
    fight = who.need(Fight)
    if not fighting(world, who):
        fight.rallied = False  # A new fight, and so a new second wind.
    fight.hot = world.tick


def _open(world: World, who: Entity, by: Entity | None = None) -> None:
    """Leave someone off balance: easier to hurt, and unable to attack."""
    fight = who.need(Fight)
    bout = who.kind == "player" and (by is None or by.kind == "player")
    fight.open = world.tick + (IN_THE_RING + (pace(who, by) if by else 0) if bout else OFF_BALANCE)
    fight.next = max(fight.next, fight.open)


def _answered(world: World, target: Entity, guard: str, attack: Attack) -> tuple[str, float]:
    """What a guard makes of a blow, and how much of it still gets through."""
    if guard == "dodge":
        return "dodged", 0
    if guard == "block" and attack.block:
        return "blocked", max(0.0, 20 - number(world, target, "absorb")) / 100
    if guard == "block" and (brace := number(world, target, "brace")):
        return "blocked", max(0.0, 1 - brace / 100)
    return "hit", 1


def _met(world: World, who: Entity, target: Entity, harm: float, *, ember: bool) -> float:
    """What a blow comes to, once skill, armour and footing have had their say."""
    theirs, foe = target.need(Fight), foe_of(world, target)
    if ember:
        harm *= foe.burns if foe else 30 / (30 + number(world, target, "warmth"))
    else:
        harm *= 30 / (30 + armour_of(world, target))
    if theirs.open > world.tick:
        harm *= 1.5 + number(world, who, "followup") / 100
    finish = number(world, who, "finish")
    if finish and level(world, target, HEALTH) < most(world, target, HEALTH) / 4:
        harm *= 1 + finish / 100
    return harm


def _learn_from(world: World, target: Entity, how: str, force: float) -> None:
    if how == "dodged":
        practise(world, target, SHADOW, 1 + force / 20)
    elif how == "blocked":
        practise(world, target, GUARD, 2 + force / 10)
    else:
        practise(world, target, GUARD, 1)


def unbalance(world: World, who: Entity, target: Entity, *, anything: bool = False) -> bool:
    """Put someone off what they were about to do. Only ``anything`` stops every blow."""
    fight, task = target.need(Fight), task_of(world, target)
    fight.hot = world.tick
    if task is None:
        return False
    fight.guard = ""
    if target.kind == "npc" and not anything:
        blow = coming(world, target)
        if blow is None or not blow.shove:
            return False
    if _still_standing(world, who, target):
        return False
    if task.name == "swing" and target.kind == "player" and not MOVES[fight.move or CUT].shove:
        return False
    interrupt(world, target)
    _open(world, target)
    return True


def coming(world: World, creature: Entity) -> Blow | None:
    """The blow a creature has on its way, if it has one."""
    task = task_of(world, creature)
    return world.content.find(Blow, str(task.data.get("blow", ""))) if task else None


def _still_standing(world: World, who: Entity, creature: Entity) -> int:
    """Count someone's shove. Returns how many more people it needs."""
    blow, task = coming(world, creature), task_of(world, creature)
    if blow is None or task is None or blow.shoves == 1:
        return 0
    task.data["shoved"] = " ".join({*_shoved_by(world, creature), who.id})
    return more_shoves(world, creature)


def _shoved_by(world: World, creature: Entity) -> list[str]:
    task = task_of(world, creature)
    return str(task.data.get("shoved", "")).split() if task else []


def more_shoves(world: World, creature: Entity) -> int:
    """How many more people have to shove something that somebody has shoved already."""
    blow, shoved = coming(world, creature), _shoved_by(world, creature)
    return max(0, blow.shoves - len(shoved)) if blow and shoved else 0


def the(world: World, who: Entity) -> str:
    """Someone's name in the middle of a sentence."""
    return f"the {world.name(who)}" if world.is_common(who) else world.name(who)


def press_on(world: World, who: Entity) -> None:
    """Go back to attacking, if that is what they were doing."""
    if holder_of(world, who):
        return
    target = opponent(world, who)
    if target is None:
        who.need(Fight).target = ""
        interrupt(world, who)
        return
    swift = int(number(world, who, "swift"))
    data: dict[str, str | int | float | bool] = {}
    ticks = max(2, SWING - swift)
    if target.kind == "player":
        ticks = wind_up(world, who, target, swift)
        data = {"target": target.id, "shown": True}
    begin_task(world, who, "swing", ticks, data, f"fighting {the(world, target)}")


def opponent(world: World, who: Entity) -> Entity | None:
    """Whom someone is attacking, if they are still here to be attacked."""
    target = world.get(who.need(Fight).target)
    if target is None or target.place != who.place or may_harm(world, who, target):
        return None
    return target


def set_upon(world: World, who: Entity, target: Entity) -> None:
    """Have someone go on to attack whoever they have just done something else to."""
    if world.get(target.id):
        who.need(Fight).target = target.id
        press_on(world, who)


SWING, SHOVE = 3, 1
"""How many seconds each takes."""
