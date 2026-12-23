"""What builders can say about errands in their rules."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from engine.content.rules import Condition, Effect, RuleContext
from engine.content.types import NpcRef, Ref
from engine.play.conditions import speaker
from engine.play.errands.dealing import discuss
from engine.play.errands.work import Errands


class OfferWork(Effect):
    """Someone says what they need doing, or settles up for what has been done."""

    npc: NpcRef | None = None
    """Who. Left out, it is whoever is speaking."""

    def apply(self, ctx: RuleContext) -> None:
        npc = speaker(ctx, self.npc)
        if npc and ctx.actor and not discuss(ctx.world, ctx.actor, npc):
            ctx.world.tell(ctx.actor, f"{ctx.world.name(npc)} has nothing for you just now.")


class HasDone(Condition):
    """The player has finished some kind of repeated work at least this often."""

    errand: Annotated[str, Ref("errand")]
    """Which kind of work."""
    count: int = Field(default=1, ge=1)
    """How many times."""

    def test(self, ctx: RuleContext) -> bool:
        state = ctx.actor.get(Errands) if ctx.actor else None
        return state is not None and state.done.get(self.errand, 0) >= self.count
