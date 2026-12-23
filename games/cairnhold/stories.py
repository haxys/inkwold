"""What Cairnhold's stories need to ask and do, beyond what every game's can."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import Field

from engine.api import (
    Component,
    Condition,
    Effect,
    Entity,
    Game,
    NpcRef,
    RuleContext,
    World,
    level,
    shift,
    worth_of,
)
from games.cairnhold.purse import pay
from games.cairnhold.shadow import creeping, hidden_from
from games.cairnhold.vitals.fights import Fight
from games.cairnhold.wrought import GRADES, PLAIN, Made

GaugeName = Literal["health", "stamina", "ember"]
GradeName = Literal["rough", "plain", "fine", "superb", "masterly"]


@dataclass(slots=True)
class Summoned(Component):
    """A creature that a story brought in. It goes when there is nobody left to meet it."""


class Left(Condition):
    """The player has at least this much of something to spend now."""

    of: GaugeName
    """Health, stamina or ember."""
    at_least: int = Field(ge=1)
    """How much."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and level(ctx.world, ctx.actor, self.of) >= self.at_least


class Unseen(Condition):
    """The player is keeping out of sight, and no creature here has noticed."""

    def test(self, ctx: RuleContext) -> bool:
        who = ctx.actor
        if who is None or not creeping(who):
            return False
        near = [e for e in ctx.world.around(who) if e.kind == "npc"]
        return all(hidden_from(who, e) for e in near if e.has(Fight))


class HasWork(Condition):
    """The player carries something they made themselves, of some kind and at least this good."""

    tag: str
    """A tag the item must have: weapon, armour, brew."""
    grade: GradeName = "plain"
    """How well it must have come out."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and bool(_work(ctx.world, ctx.actor, self.tag, self.grade))


class OwnWork(Condition):
    """This thing was made by the player, and came out at least this good."""

    grade: GradeName = "plain"
    """How well it must have come out."""

    def test(self, ctx: RuleContext) -> bool:
        if ctx.actor is None or ctx.this is None:
            return False
        return _is_work(ctx.world, ctx.actor, ctx.this, self.grade)


class PayForWork(Effect):
    """Pay the player for something they made, and pay more the better it came out."""

    silver: int = Field(ge=1, le=10_000)
    """What a plain one earns."""

    def apply(self, ctx: RuleContext) -> None:
        self.repeat(ctx, 1)

    def repeat(self, ctx: RuleContext, times: int) -> None:
        if ctx.actor is None or ctx.this is None:
            return
        made = ctx.this.get(Made)
        grade = GRADES[made.grade] if made else GRADES[PLAIN]
        each = round(self.silver * (1 + max(0, grade.worth - 1) / 2))
        pay(ctx.actor, each * times)
        name, more = ctx.world.name(ctx.this), each - self.silver
        what = f"The {name} earns" if times == 1 else f"Each {name} earns"
        extra = f", which is {more} more for how well it is made" if more > 0 else ""
        ctx.world.tell(ctx.actor, f"{what} you {each} silver{extra}.", "notice")


class HandOver(Effect):
    """Take something the player made, at least this good. The least costly goes."""

    tag: str
    """A tag the item must have: weapon, armour, brew."""
    grade: GradeName = "plain"
    """How well it must have come out."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor is None:
            return
        for item in _work(ctx.world, ctx.actor, self.tag, self.grade)[:1]:
            name = ctx.world.name(item)
            ctx.world.destroy(item)
            ctx.world.tell(ctx.actor, f"You hand over the {name}.", "quiet")


def _work(world: World, who: Entity, tag: str, grade: str) -> list[Entity]:
    found = []
    for item in world.items(who.id):
        kind = world.item(item)
        suits = kind is not None and tag in kind.tags and not world.is_worn(item)
        if suits and _is_work(world, who, item, grade):
            found.append(item)
    return sorted(found, key=lambda i: worth_of(world, i))


def _is_work(world: World, who: Entity, item: Entity, grade: str) -> bool:
    least = next(i for i, g in enumerate(GRADES) if (g.word or "plain") == grade)
    made = item.get(Made)
    return made is not None and made.maker == world.name(who) and made.grade >= least


class Spend(Effect):
    """Use up some of the player's Health, Stamina or Ember. It never kills."""

    of: GaugeName
    """Health, stamina or ember."""
    by: int = Field(ge=1)
    """How much."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            least = 1 if self.of == "health" else 0
            now = level(ctx.world, ctx.actor, self.of)
            shift(ctx.world, ctx.actor, self.of, -min(self.by, max(0, now - least)))


class Summon(Effect):
    """Bring in a creature here, unless there is one already. It goes when everyone has left."""

    npc: NpcRef
    """Which kind. It needs 'many: true'."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.here is None:
            return
        near = ctx.world.characters(ctx.here.id)
        if any(e.proto == self.npc for e in near):
            return
        ctx.world.spawn_npc(self.npc, ctx.here.id).need(Summoned)


def _dismiss(world: World) -> None:
    for creature in world.of_kind("npc"):
        if creature.has(Summoned):
            near = world.around(creature)
            if not any(e.kind == "player" for e in near):
                world.destroy(creature)


def install(game: Game) -> None:
    game.add_component("summoned", Summoned)
    game.add_system("dismiss", _dismiss, every=5)
    game.add_condition("left", Left)
    game.add_condition("unseen", Unseen)
    game.add_condition("has_work", HasWork)
    game.add_condition("own_work", OwnWork)
    game.add_effect("hand_over", HandOver)
    game.add_effect("pay_for_work", PayForWork)
    game.add_effect("spend", Spend)
    game.add_effect("summon", Summon)
