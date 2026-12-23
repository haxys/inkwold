"""Money, and what it is counted in."""

from __future__ import annotations

from pydantic import Field

from engine.api import Condition, Effect, Entity, Panel, Row, RuleContext, World, text

PURSE = "tallies"


def purse(player: Entity) -> int:
    held = player.vars.get(PURSE, 0)
    return held if isinstance(held, int) else 0


def pay(player: Entity, amount: int) -> None:
    player.vars[PURSE] = purse(player) + amount


class Tallies(Condition):
    """The player has at least this much money."""

    at_least: int = Field(ge=1)
    """How many they need."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and purse(ctx.actor) >= self.at_least


class Pay(Effect):
    """Give the player money, or take it with a negative number."""

    amount: int
    """How many tallies. Below 0 takes them."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            pay(ctx.actor, max(self.amount, -purse(ctx.actor)))
            if self.amount > 0:
                ctx.world.tell(ctx.actor, f"You are {self.amount} tallies better off.", "notice")


def _rows(world: World, player: Entity) -> list[Row]:
    return [Row("Tallies", (text(str(purse(player))),))]


PANEL = Panel("purse", "Purse", _rows, order=20)
