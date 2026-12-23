"""Skills, for those who write rules."""

from __future__ import annotations

from pydantic import Field

from engine.api import Condition, Effect, RuleContext
from games.cairnhold.skills.definitions import (
    Learned,
    PerkRef,
    SkillRef,
    SpellRef,
    has_perk,
    skill_of,
)
from games.cairnhold.skills.growing import improve, practise


class SkillIs(Condition):
    """The player is good enough at a skill."""

    skill: SkillRef
    """Which."""
    at_least: int = Field(ge=1, le=100)
    """How good."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and skill_of(ctx.actor, self.skill) >= self.at_least


class KnowsPerk(Condition):
    """The player has chosen a perk."""

    perk: PerkRef
    """Which."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and has_perk(ctx.actor, self.perk)


class Train(Effect):
    """Make the player better at a skill at once, as a teacher or their past might."""

    skill: SkillRef
    """Which."""
    by: int = Field(default=5, ge=1, le=50)
    """How many points."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            improve(ctx.world, ctx.actor, self.skill, self.by)


class Practise(Effect):
    """Let the player practise a skill, as if they had been using it."""

    skill: SkillRef
    """Which."""
    amount: int = Field(default=5, ge=1, le=500)
    """How much. A newcomer needs 10 for a point, and someone who is good needs 50."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            practise(ctx.world, ctx.actor, self.skill, self.amount)


class Teach(Effect):
    """Teach the player a spell."""

    spell: SpellRef
    """Which."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor and self.spell not in ctx.actor.need(Learned).spells:
            ctx.actor.need(Learned).spells.append(self.spell)
