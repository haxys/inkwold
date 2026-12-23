"""Brewing, for those who write rules."""

from __future__ import annotations

from pydantic import Field

from engine.api import Effect, RuleContext, shift
from games.cairnhold.vitals.gauges import EMBER, HEALTH, STAMINA


class Restore(Effect):
    """Give the player back some Health, Stamina or Ember."""

    health: int = Field(default=0, ge=0, le=1000)
    """How much Health."""
    stamina: int = Field(default=0, ge=0, le=1000)
    """How much Stamina."""
    ember: int = Field(default=0, ge=0, le=1000)
    """How much Ember."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            given = {HEALTH: self.health, STAMINA: self.stamina, EMBER: self.ember}
            for gauge, by in given.items():
                shift(ctx.world, ctx.actor, gauge, by)
