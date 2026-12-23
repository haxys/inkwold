"""What dangerous creatures do: watch, choose a blow, show it, and land it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import Field

from engine.api import (
    Departed,
    Effect,
    Entity,
    Event,
    Game,
    Left,
    Line,
    RuleContext,
    View,
    World,
    begin_task,
    interrupt,
    join,
    link,
    task_of,
    text,
)
from games.cairnhold.afflictions import poison
from games.cairnhold.fight.blows import Attack, coming, strike
from games.cairnhold.fight.held import seize
from games.cairnhold.shadow import sees
from games.cairnhold.vitals.creatures import Blow, Foe, foe_of
from games.cairnhold.vitals.fights import Fight, Hurt, holder_of

VENOM_LASTS = 6
"""Seconds that venom goes on hurting."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Noticed(Event):
    """A creature saw someone, and is making up its mind."""

    kind = "noticed"
    target: str
    words: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Gathered(Event):
    """A creature has begun a blow that will land in a few seconds."""

    kind = "gathered"
    target: str
    blow: str
    meant: tuple[str, ...] = ()
    """Everyone it will land on, if that is more than one."""


def prowl(world: World) -> None:
    """Let every creature that shares a room with somebody decide what to do."""
    for room in dict.fromkeys(player.place for player in world.players() if player.place):
        for creature in world.characters(room):
            foe = foe_of(world, creature)
            if foe and task_of(world, creature) is None:
                _decide(world, creature, foe)


class Soothe(Effect):
    """Every creature here loses interest in fighting, for a while."""

    seconds: int = Field(default=60, ge=1, le=600)
    """How long for."""

    def apply(self, ctx: RuleContext) -> None:
        place = ctx.here.id if ctx.here else ""
        for creature in ctx.world.characters(place):
            if foe_of(ctx.world, creature):
                fight = creature.need(Fight)
                fight.calm, fight.target = ctx.world.tick + self.seconds, ""
                creature.drop(Hurt)
                if task_of(ctx.world, creature):
                    interrupt(ctx.world, creature)
        if ctx.actor:
            ctx.actor.need(Fight).target = ""


def settle_down(world: World) -> None:
    """Creatures left alone forget who was there, and lick their wounds."""
    for creature in world.of_kind("npc"):
        fight = creature.get(Fight)
        here = world.around(creature)
        if (fight or creature.has(Hurt)) and not any(e.kind == "player" for e in here):
            creature.drop(Fight)
            creature.drop(Hurt)


def how_many(people: int) -> str:
    return {2: "two", 3: "three", 4: "four", 5: "five"}.get(people, str(people))


def about_to_hit(world: World, creature: Entity, target: str) -> bool:
    task = task_of(world, creature)
    if task is None or task.name != "blow":
        return False
    if task.data.get("target") == target:
        return True
    blow = coming(world, creature)
    return bool(blow and blow.wide and target in creature.need(Hurt).by)


def _in_reach(world: World, creature: Entity, target: Entity, blow: Blow) -> list[Entity]:
    """Everyone a blow is meant for."""
    if not blow.wide:
        return [target]
    near = [e for e in world.around(creature) if e.kind == "player"]
    return [e for e in near if e is target or e.id in creature.need(Hurt).by]


def _decide(world: World, creature: Entity, foe: Foe) -> None:
    """Have a creature with nothing to do watch, wait, or begin a blow."""
    fight = creature.need(Fight)
    if fight.calm > world.tick:
        return
    prey = _prey(world, creature, foe)
    if not prey:
        fight.target = ""
        return
    if world.tick < fight.next:
        return
    current = [p for p in prey if p.id == fight.target]
    # It mostly keeps to whoever it is on, so that friends can draw it off and be rescued.
    target = current[0] if current and world.rng.randrange(100) < 70 else world.rng.choice(prey)
    if any(about_to_hit(world, other, target.id) for other in world.around(target)):
        return  # They take turns, so that every blow can be seen coming and answered.
    blows = foe.blows
    if holder_of(world, target):  # One pair of hands is enough to be in.
        blows = tuple(b for b in blows if not world.content.need(Blow, b).holds) or blows
    _begin(world, creature, target, world.rng.choice(blows))


def _prey(world: World, creature: Entity, foe: Foe) -> list[Entity]:
    """Whom a creature would attack now: those who hurt it, or else those it has watched enough."""
    fight = creature.need(Fight)
    here = [e for e in world.around(creature) if e.kind == "player"]
    people = [e for e in here if sees(world, creature, e)]
    enemies = creature.need(Hurt).by
    prey = [p for p in people if p.id in enemies]
    seen = {p.id for p in people}
    fight.noticed = {id: tick for id, tick in fight.noticed.items() if id in seen}
    if foe.wary is None:
        return prey
    for person in people:
        if person.id not in fight.noticed:
            fight.noticed[person.id] = world.tick
            if not prey:
                _look_up(world, creature, person, foe)
    return prey or [p for p in people if world.tick - fight.noticed[p.id] >= foe.wary]


def _look_up(world: World, creature: Entity, person: Entity, foe: Foe) -> None:
    world.emit(
        Noticed(actor=creature.id, target=person.id, place=creature.place, words=foe.notices)
    )


def _begin(world: World, creature: Entity, target: Entity, ref: str) -> None:
    """Show a blow that will land in a few seconds."""
    blow = world.content.find(Blow, ref)
    if blow is None:
        return
    creature.need(Fight).target = target.id
    meant = _in_reach(world, creature, target, blow)
    longer = max(each.need(Fight).longer for each in meant)
    data: dict[str, str | int | float | bool] = {
        "blow": ref,
        "target": target.id,
        "longer": longer,
    }
    begin_task(world, creature, "blow", blow.ready + longer, data, "about to attack")
    world.emit(
        Gathered(
            actor=creature.id,
            target=target.id,
            place=creature.place,
            blow=ref,
            meant=tuple(each.id for each in meant),
        )
    )


def _land(world: World, creature: Entity, data: dict[str, Any]) -> None:
    """A blow lands on whoever it was meant for, wherever they have got to by now."""
    blow, foe = world.content.find(Blow, data["blow"]), foe_of(world, creature)
    target = world.get(data["target"])
    # What was added to the warning comes off the rest that follows, so a fight is no easier for it.
    longer = int(data.get("longer", 0))
    creature.need(Fight).next = world.tick + max(1, (foe.pause if foe else 1) - longer)
    if blow and target:
        for each in _in_reach(world, creature, target, blow):
            if world.get(creature.id) and each in world.around(creature):
                _hit(world, creature, each, blow)
    if target and holder_of(world, target) is creature:
        creature.need(Fight).next = world.tick + 1  # It has nothing to be careful of.


def _hit(world: World, creature: Entity, target: Entity, blow: Blow) -> None:
    blocked = blow.block and target.need(Fight).guard == "block"
    attack = Attack(blow.force, blow.hit, block=blow.block, shove=blow.shove, ember=blow.ember)
    done = strike(world, creature, target, attack)
    if not done or blocked or target.place != creature.place:
        return
    if blow.venom:
        poison(world, target, creature, blow.venom, VENOM_LASTS)
    if blow.holds and world.get(creature.id):
        seize(world, target, creature, blow.holds, blow.crush)


def _turned_back(world: World, event: Departed) -> None:
    """Whoever walks out on a blow that is already coming gets it in the back."""
    runner = world.get(event.actor)
    if runner is None or runner.kind != "player" or not event.way:
        return
    for creature in world.characters(event.place or ""):
        task = task_of(world, creature)
        blow = world.content.find(Blow, str(task.data.get("blow", ""))) if task else None
        if task and blow and task.data.get("target") == runner.id:
            interrupt(world, creature)
            _hit(world, creature, runner, blow)


def _forget(world: World, event: Left) -> None:
    """Someone who drops out mid-fight is left alone."""
    for creature in world.characters(event.place or ""):
        fight = creature.get(Fight)
        if fight and fight.target == event.actor:
            fight.target = ""


def _noticed(event: Noticed, view: View) -> Line | None:
    if not view.is_reader(event.target):
        return None
    line = view.line(event, f"{{actor}} {event.words}.", "warning")
    line.spans += [text(" You could "), link("attack"), text(", or leave.")]
    return line


def _gathered(event: Gathered, view: View) -> Line | None:
    blow = view.world.content.find(Blow, event.blow)
    if blow is None:
        return None
    many = (
        f" It would take {how_many(blow.shoves)} of you to shove it off that."
        if blow.shoves > 1
        else ""
    )
    if not any(view.is_reader(id) for id in {event.target, *event.meant}):
        words = f"{{actor}} {blow.tell}, facing {{target}}.{many}"
        return view.line(event, words, "action" if many else "quiet", target=event.target)
    line = view.line(event, f"{{actor}} {blow.tell}.{many}", "warning")
    if holder_of(view.world, view.viewer):
        return line
    ways = join([[link("Block")], [link("dodge")], [link("shove")]], "or")
    line.spans += [text(" "), *ways, text("?")]
    line.data["urgent"] = True
    return line


def _answers(world: World, player: Entity) -> list[str]:
    """What to type while a blow is on its way."""
    near = world.around(player)
    if holder_of(world, player):
        return []
    if any(about_to_hit(world, creature, player.id) for creature in near):
        return ["block", "dodge", "shove"]
    mine = world.get(player.need(Fight).target)
    blow = coming(world, mine) if mine in near and mine else None
    return ["shove"] if blow and blow.shoves > 1 else []


def _looks_like_work(world: World, viewer: Entity, who: Entity) -> str:
    """Warn whoever is looking at something that they would be sorry to take on alone."""
    foe = foe_of(world, who)
    if foe is None or foe.people == 1:
        return ""
    number = how_many(foe.people)
    return f"This would take {number} people, and they would have to look out for each other."


def install(game: Game) -> None:
    game.add_urgent(_answers)
    game.add_describer(_looks_like_work)
    game.add_effect("soothe", Soothe)
    game.add_event(Noticed, _noticed)
    game.add_event(Gathered, _gathered)
    game.add_task("blow", _land)
    game.add_system("prowling", prowl)
    game.add_system("settling down", settle_down, every=10)
    game.on(Departed, _turned_back)
    game.on(Left, _forget)
