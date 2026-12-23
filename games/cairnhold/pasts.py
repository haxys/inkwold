"""Who someone was before they came up the road: a head start, and a story nobody else has.

A past closes nothing. It says where someone begins, and which of the valley's stories is theirs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from engine.api import (
    Component,
    Condition,
    ContentType,
    Definition,
    Effect,
    Entity,
    Game,
    ItemRef,
    Line,
    Reader,
    Ref,
    Refused,
    Row,
    RuleContext,
    Section,
    Turn,
    World,
    article,
    capital,
    choice_slot,
    command,
    link,
    show_sheet,
    text,
)
from games.cairnhold.skills.definitions import SkillRef
from games.cairnhold.skills.growing import improve

PastRef = Annotated[str, Ref("past")]


class Past(Definition):
    """Who a player can have been before the game begins. They choose one, once."""

    name: str
    """What to call someone who was one: 'soldier'."""
    says: str
    """How they would put it themselves: 'I carried a spear.'"""
    summary: str
    """What it gives them, in a sentence."""
    skills: dict[SkillRef, Annotated[int, Field(ge=1, le=20)]] = Field(default_factory=dict)
    """How many points each skill starts ahead."""
    lends: dict[str, float] = Field(default_factory=dict)
    """What it adds to their numbers for good."""
    brings: tuple[ItemRef, ...] = ()
    """What they still have from then."""
    order: int = 50
    """Where it comes in lists."""


@dataclass(slots=True)
class Before(Component):
    """Who someone was."""

    past: str = ""


def past_of(world: World, who: Entity) -> Past | None:
    """Who someone was, if they have said."""
    before = who.get(Before)
    return world.content.find(Past, before.past) if before else None


def every_past(world: World) -> list[Past]:
    return sorted(world.content.all(Past).values(), key=lambda past: (past.order, past.id))


def remember(world: World, who: Entity, past: Past) -> None:
    """Settle who someone was, and give them what comes of it."""
    if who.need(Before).past:
        return
    who.need(Before).past = past.id
    world.tell(who, f"You were {article(past.name)}. {past.summary}", "notice")
    for skill, by in past.skills.items():
        improve(world, who, skill, by)
    for item in past.brings:
        brought = world.spawn(item, who.id)
        world.tell(who, f"You still have {world.label(brought)}.", "notice")


class WasOnce(Condition):
    """The player has said that they were this before they came."""

    past: PastRef
    """Which past."""

    def test(self, ctx: RuleContext) -> bool:
        before = ctx.actor.get(Before) if ctx.actor else None
        return before is not None and before.past == self.past


class HasPast(Condition):
    """The player has said who they were before they came."""

    def test(self, ctx: RuleContext) -> bool:
        before = ctx.actor.get(Before) if ctx.actor else None
        return before is not None and bool(before.past)


class Remember(Effect):
    """Settle who the player was before they came. It does nothing if they have said already."""

    past: PastRef
    """Which past."""

    def apply(self, ctx: RuleContext) -> None:
        past = ctx.world.content.find(Past, self.past)
        if ctx.actor and past:
            remember(ctx.world, ctx.actor, past)


@command(
    "past",
    "",
    "{past:past}",
    help="Say who you were before you came up the road. You choose once.",
    verbs=["background", "pasts", "i was", "i was a", "origin"],
    group="Knowing",
    details="It gives you a head start, something to carry, and a story of your own to finish. It "
    "closes nothing: you can still get good at anything.",
)
def tell_past(turn: Turn) -> None:
    world, player = turn.world, turn.player
    mine = past_of(world, player)
    if not turn.has("past"):
        if mine:
            turn.tell(f"You were {article(mine.name)}. {mine.summary}")
        else:
            show_sheet(world, player, "Who were you?", _choices(world), "past")
        return
    if mine:
        raise Refused(f"You were {article(mine.name)}. That can't be changed now.")
    remember(world, player, world.content.need(Past, turn.text("past")))


def _choices(world: World) -> list[Section]:
    rows = tuple(
        Row(
            capital(past.name),
            (text(f"“{past.says}” {past.summary} "), link("Choose", f"past {past.name}")),
        )
        for past in every_past(world)
    )
    return [Section("", rows, "You can choose once, now or later. None of them closes anything.")]


def _named(reader: Reader) -> dict[str, tuple[str, ...]]:
    return {past.id: (past.name,) for past in every_past(reader.world)}


def _lent(world: World, who: Entity, name: str) -> float:
    past = past_of(world, who)
    return past.lends.get(name, 0.0) if past else 0.0


def _described(world: World, viewer: Entity, target: Entity) -> str:
    past = past_of(world, target) if target.kind == "player" else None
    return f"They were once {article(past.name)}." if past else ""


def _hint(world: World, who: Entity) -> None:
    words = [text("Who were you before this? Say so whenever you like, with "), link("past")]
    world.show(who, Line("hint", [*words, text(".")], "quiet"))


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "past",
            Past,
            "pasts.yaml",
            "Who a player can have been before the game begins.",
            "name: sailor\nsays: I went to sea, and I came back.\nsummary: You keep your feet.\n"
            "skills: {{skill}: 5}\n",
            shared=True,
        )
    )
    game.add_component("before", Before)
    game.add_condition("was", WasOnce)
    game.add_condition("has_past", HasPast)
    game.add_effect("remember", Remember)
    game.add_slot(
        choice_slot("past", "a past", _named, "There's no past called “{}”. “Past” lists them.")
    )
    game.add_command(tell_past)
    game.add_lender(_lent)
    game.add_describer(_described)
    game.on_newcomer(_hint)
    game.add_mechanic("pasts", "Someone's past gives a head start and a story of their own.")
