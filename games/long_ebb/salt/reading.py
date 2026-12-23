"""Watching a moment, and casting it in glass."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from engine.api import (
    Choice,
    Claim,
    Component,
    Condition,
    Entity,
    Event,
    Found,
    Line,
    Match,
    Memory,
    Missing,
    Reader,
    RuleContext,
    Slot,
    Turn,
    Word,
    World,
    await_choice,
    best_named,
    carried,
    command,
    key_words,
    link,
    one_of,
    recall,
    text,
)
from games.long_ebb.salt.moments import Moment, disproves, moments
from games.long_ebb.salt.traces import salted

BLANK = "common.glass_blank"
CAST = "common.cast"


@dataclass(slots=True)
class Reading(Component):
    """Which authored moments a player has watched."""

    seen: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class Casting(Component):
    """A moment held in glass."""

    title: str = ""
    lines: list[str] = field(default_factory=list)
    claim: Claim | None = None
    echo: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Recalled(Event):
    """A player watched a moment held in a room's salt. ``echo`` is set if it was authored."""

    kind = "recalled"
    echo: str = ""


def _find_moment(reader: Reader, query: Sequence[Word]) -> Match:
    here = moments(reader.world, reader.player, reader.here)
    if len(query) == 1 and query[0].low.isdecimal():
        index = int(query[0].low) - 1
        if 0 <= index < len(here):
            return Found(here[index])
        return Missing("The salt here doesn't hold that many moments.")
    named = ((index, [moment.title, moment.when]) for index, moment in enumerate(here))
    best = best_named(key_words(query), named)
    if len(best) == 1:
        return Found(here[best[0]])
    return one_of(
        best,
        lambda index: (here[index].title, str(index + 1)),
        "The salt here holds nothing like that. “Recall” lists what it does hold.",
    )


MOMENT = Slot(
    "moment",
    "a moment in the salt",
    _find_moment,
    lambda reader: [m.title for m in moments(reader.world, reader.player, reader.here)],
)


@command(
    "recall",
    "",
    "{moment:moment}",
    help="Read the salt to see what happened here.",
    verbs=["read the salt", "read salt", "listen to the salt", "watch", "relive"],
    group="Salt",
    details="On its own it lists the moments you can make out. Name one, or give its number, to "
    "watch it. Fresh traces fade in hours; deeds last for days. The salt does not lie, but it "
    "only knows this place.",
    examples=["recall"],
)
def recall_(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if turn.has("moment"):
        _watch(world, player, turn.args["moment"])
        return
    here = moments(world, player, turn.here)
    if not here:
        why = (
            "Nobody has done much here lately."
            if salted(world, turn.here)
            else "There is no salt in this place."
        )
        turn.tell(f"You wet a finger, touch the wall, and wait. Nothing comes. {why}")
        return
    turn.tell("You touch the white crust and let it speak. It holds:", "story")
    for index, moment in enumerate(here, 1):
        spans = [link(f"{index}. {moment.title}", f"recall {index}"), text(f", {moment.when}")]
        turn.show(Line("option", spans))
    choices = [Choice(moment.title, f"recall {index}") for index, moment in enumerate(here, 1)]
    await_choice(player, "Which moment?", choices)


def _watch(world: World, player: Entity, moment: Moment) -> None:
    world.show(
        player, Line("echo", [text(f"The salt whitens. {moment.when.capitalize()}:")], "quiet")
    )
    for words in moment.lines:
        world.show(player, Line("echo", [text(words)], "story"))
    world.show(player, Line("echo", [text("Then only the wall again.")], "quiet"))
    _learn(world, player, moment)


def _learn(world: World, player: Entity, moment: Moment) -> None:
    if moment.echo:
        player.need(Reading).seen.setdefault(moment.echo, world.tick)
    if moment.claim:
        # What the salt shows is as good as having been there. What it disproves is dropped.
        for known in list(player.need(Memory).claims.values()):
            if disproves(world, moment.claim, known):
                del player.need(Memory).claims[known.id]
        recall(world, player, replace(moment.claim, source="", hops=0))
    world.emit(Recalled(actor=player.id, to=(), echo=moment.echo))


@command(
    "cast",
    "{moment:moment}",
    help="Fix a moment from the salt into a glass blank.",
    verbs=["cast a glass of", "capture"],
    group="Salt",
    details="Uses up one glass blank, which the glassworks sells. The cast can be shown to "
    "people, who believe their eyes over anything they have been told.",
    examples=["cast 1"],
)
def cast(turn: Turn) -> None:
    world, player = turn.world, turn.player
    blanks = carried(world, player, BLANK)
    if not blanks:
        turn.warn("You need a glass blank to hold it. The glassworks makes them.")
        return
    moment: Moment = turn.args["moment"]
    world.destroy(blanks[0])
    glass = world.spawn(CAST, player.id)
    glass.name = f"cast glass ({moment.title})"
    glass.put(Casting(moment.title, list(moment.lines), moment.claim, moment.echo))
    turn.tell(
        f"You press the blank to the salt until it clouds. It now holds: {moment.title}.", "story"
    )
    _learn(world, player, moment)


class Watched(Condition):
    """The player has watched an authored moment in the salt."""

    echo: str
    """The moment, by id."""

    def test(self, ctx: RuleContext) -> bool:
        reading = ctx.actor.get(Reading) if ctx.actor else None
        return reading is not None and self.echo in reading.seen


class HoldsCast(Condition):
    """The player carries a cast of an authored moment."""

    echo: str
    """The moment, by id."""

    def test(self, ctx: RuleContext) -> bool:
        if ctx.actor is None:
            return False
        held = (item.get(Casting) for item in ctx.world.items(ctx.actor.id))
        return any(c is not None and c.echo == self.echo for c in held)


def describe_glass(world: World, viewer: Entity, target: Entity) -> str:
    casting = target.get(Casting)
    if casting is None:
        return ""
    return "In the glass: " + " ".join(casting.lines)
