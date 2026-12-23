"""Silver: what people here pay each other with."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import Field

from engine.api import (
    Component,
    Condition,
    Effect,
    Entity,
    Game,
    Money,
    Panel,
    Refused,
    Row,
    RuleContext,
    Turn,
    World,
    command,
    text,
)

START = 10
"""What a newcomer has."""


@dataclass(slots=True)
class Purse(Component):
    """Someone's money, and news about it that they have yet to hear."""

    silver: int = 0
    news: list[str] = field(default_factory=list)


def silver_of(who: Entity) -> int:
    purse = who.get(Purse)
    return purse.silver if purse else 0


def pay(who: Entity, amount: int) -> None:
    """Give someone silver, or with a negative amount take it."""
    purse = who.need(Purse)
    purse.silver = max(0, purse.silver + amount)


MONEY = Money(
    has=silver_of, give=pay, say=lambda amount: f"{amount} silver", units=("silver", "coins")
)


def _tell_news(world: World) -> None:
    """Pass on what happened while someone was away, now that they can hear it."""
    for player in world.players():
        purse = player.get(Purse)
        if purse and purse.news:
            news, purse.news = purse.news, []
            for words in news:
                world.tell(player, words, "notice")


class Pay(Effect):
    """Give the player silver."""

    silver: int = Field(ge=1, le=10_000)
    """How much."""

    def apply(self, ctx: RuleContext) -> None:
        self.repeat(ctx, 1)

    def repeat(self, ctx: RuleContext, times: int) -> None:
        if ctx.actor:
            silver = self.silver * times
            pay(ctx.actor, silver)
            ctx.world.tell(ctx.actor, f"You are {silver} silver better off.", "notice")


class Charge(Effect):
    """Take silver from the player. Check that they have it with the condition 'silver'."""

    silver: int = Field(ge=1, le=10_000)
    """How much."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            pay(ctx.actor, -self.silver)
            ctx.world.tell(ctx.actor, f"You hand over {self.silver} silver.", "quiet")


class HasSilver(Condition):
    """The player has enough silver."""

    at_least: int = Field(ge=1)
    """How much."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and silver_of(ctx.actor) >= self.at_least


@command(
    "purse",
    help="See how much silver you have.",
    verbs=[
        "money",
        "silver",
        "coins",
        "how much silver",
        "how much silver do i have",
        "how much money do i have",
    ],
    group="Trading",
)
def purse(turn: Turn) -> None:
    turn.tell(f"You have {silver_of(turn.player)} silver.")


@command(
    "pay",
    "{number:number} silver|coins to {who:character}",
    "{who:character} {number:number} silver|coins",
    "{who:character} {number:number}",
    help="Give someone else some of your silver.",
    verbs=["give", "hand"],
    group="Trading",
)
def hand_over(turn: Turn) -> None:
    world, player, who, silver = turn.world, turn.player, turn.entity("who"), turn.number("number")
    if who.kind != "player" or who is player:
        raise Refused(f"{world.name(who)} won't take it. Shops have prices, and friends don't.")
    if not 1 <= silver <= silver_of(player):
        raise Refused(f"You have {silver_of(player)} silver.")
    pay(player, -silver)
    pay(who, silver)
    turn.tell(f"You give {world.name(who)} {silver} silver.")
    world.tell(who, f"{world.name(player)} gives you {silver} silver.", "notice")


def _rows(world: World, player: Entity) -> list[Row]:
    return [Row("Silver", (text(str(silver_of(player))),))]


def install(game: Game) -> None:
    game.add_component("purse", Purse)
    game.use_money(MONEY)
    game.add_command(purse)
    game.add_command(hand_over)
    game.add_system("purse_news", _tell_news, every=2)
    game.add_panel(Panel("purse", "Purse", _rows, order=30))
    game.on_newcomer(lambda world, who: pay(who, START))
    game.add_effect("pay", Pay)
    game.add_effect("charge", Charge)
    game.add_condition("silver", HasSilver)
