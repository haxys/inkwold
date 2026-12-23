"""Fights, for those who write rules and goals."""

from __future__ import annotations

from collections.abc import Iterator

from pydantic import Field

from engine.api import Condition, NpcRef, RuleContext, World
from games.cairnhold.vitals.fights import Bested, Fell


def felled(world: World, event: Fell) -> Iterator[tuple[str, str, int]]:
    """Everyone who had a hand in it can say that they did it."""
    for id in event.helped:
        yield id, event.what, 1


class HasBested(Condition):
    """The player has helped to kill some of a kind of creature."""

    npc: NpcRef
    """Which kind."""
    count: int = Field(default=1, ge=1)

    def test(self, ctx: RuleContext) -> bool:
        bested = ctx.actor.get(Bested) if ctx.actor else None
        return bested is not None and bested.kinds.get(self.npc, 0) >= self.count
