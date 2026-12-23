"""What each player can perceive that others cannot.

Every newcomer brings one practised sense. It changes which passages of a description they
read, what they overhear, and how much old salt tells them.
"""

from __future__ import annotations

from typing import Literal

from engine.api import Condition, Entity, Game, Row, RuleContext, World, text

Sense = Literal["ear", "eye", "hand"]
MEANING = {
    "ear": "You catch what people murmur to each other.",
    "eye": "You can read old salt, not just fresh.",
    "hand": "You know by touch what a thing would fetch, and where.",
}


def has(player: Entity, sense: Sense) -> bool:
    return player.vars.get("sense") == sense


class HasSense(Condition):
    """The player's practised sense is ear, eye or hand."""

    sense: Sense
    """The sharp one."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and has(ctx.actor, self.sense)


def rows(world: World, player: Entity) -> list[Row]:
    sense = str(player.vars.get("sense", ""))
    return [Row("Sense", (text(MEANING[sense]),))] if sense in MEANING else []


def install(game: Game) -> None:
    game.add_condition("sense", HasSense)
    game.add_mechanic("senses", "Each player perceives something others miss.")
