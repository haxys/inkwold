"""What rival factions are fighting over: which of them has it, and how that changes.

Whoever pleases a faction pushes its side of the scale. A side that gets far enough takes what is
at stake, and keeps it until the other does the same or its own support has drained away.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Annotated

from pydantic import Field

from engine.content.contentset import ContentSet
from engine.content.problems import Fault
from engine.content.rules import Condition, RuleContext
from engine.content.types import ContentType, Definition, Part, Ref
from engine.play.factions.definition import Faction, FactionRef
from engine.play.panels import Row
from engine.play.sheets import Section
from engine.play.view import View
from engine.text import Line, capital, text
from engine.world.components import Presence
from engine.world.entity import Component
from engine.world.events import Event
from engine.world.world import World

ContestRef = Annotated[str, Ref("contest")]


class Side(Part):
    """One of the two factions in a contest, and what comes of its winning."""

    faction: FactionRef
    """Which faction."""
    wins: str
    """What everyone reads when it takes what is at stake."""
    brings: str
    """What there is while it has it, in a sentence."""
    lends: dict[str, float] = Field(default_factory=dict)
    """What it adds to the numbers of its members while it does."""


class Contest(Definition):
    """Something that two factions both want, which only one of them can have at a time."""

    name: str
    """What is at stake: 'the road at night'."""
    summary: str
    """Why each of them wants it, in a sentence or two."""
    sides: tuple[Side, Side]
    """The two factions."""
    ends: str
    """What everyone reads when neither has it any more."""
    needs: int = Field(default=100, ge=1, le=100_000)
    """How much more has to be done for one side than for the other before it takes it."""
    most: int = Field(default=30, ge=1, le=100_000)
    """The most that one thing done for a side can count."""
    fades: int = Field(default=10, ge=0, le=100_000)
    """How much of the lead is forgotten each day."""
    order: int = 50
    """Where it comes in lists."""

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        if self.sides[0].faction == self.sides[1].faction:
            yield ("sides",), "a faction can't fight itself; name two"


CONTEST = ContentType(
    "contest",
    Contest,
    "contests.yaml",
    "Something that two factions both want, which only one of them can have at a time.",
    "name: the big field\nsummary: Everyone wants the big field.\n"
    "sides:\n- {faction: {faction}, wins: They have it., brings: It is theirs.}\n"
    "- {faction: {faction}, wins: The others have it., brings: It is the others'.}\n"
    "ends: Nobody has it now.\n",
)


@dataclass(slots=True)
class Contests(Component):
    """How every contest stands."""

    leads: dict[str, int] = field(default_factory=dict)
    """How far ahead the first side is. Less than 0 is the second side's lead."""
    held: dict[str, str] = field(default_factory=dict)
    """The faction that has what is at stake, for each contest where one does."""
    day: int = 0
    """The day that leads last faded."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ContestTurned(Event):
    """A faction took what it was fighting over, or lost it to nobody."""

    kind = "contest_turned"
    contest: str
    faction: str
    """Who has it now. Empty if nobody does."""
    words: str


# --- How they stand ---------------------------------------------------------------------------


def contests(world: World) -> list[Contest]:
    """Every contest, in the order they are listed."""
    return sorted(world.content.all(Contest).values(), key=lambda each: (each.order, each.id))


def holder(world: World, contest: str) -> str:
    """The id of the faction that has what a contest is about, or nothing."""
    return world.part(Contests).held.get(contest, "")


def push(world: World, faction: Faction, by: int) -> None:
    """Count something done for a faction in everything that it is fighting over."""
    state = world.part(Contests)
    state.day = state.day or world.day
    for contest in contests(world):
        for side, way in zip(contest.sides, (1, -1), strict=True):
            if side.faction == faction.id:
                _shift(world, contest, way * min(by, contest.most))


def _shift(world: World, contest: Contest, by: int) -> None:
    state = world.part(Contests)
    lead = state.leads.get(contest.id, 0) + by
    # A lead has a top, so that what it took to win can always be undone.
    lead = state.leads[contest.id] = max(-contest.needs, min(contest.needs, lead))
    has = state.held.get(contest.id, "")
    for side, way in zip(contest.sides, (1, -1), strict=True):
        if lead * way >= contest.needs and has != side.faction:
            state.held[contest.id] = side.faction
            _announce(world, contest, side.faction, side.wins)
        elif has == side.faction and lead * way <= 0:
            del state.held[contest.id]
            _announce(world, contest, "", contest.ends)


def _announce(world: World, contest: Contest, faction: str, words: str) -> None:
    awake = [who.id for who in world.players() if who.need(Presence).online]
    world.emit(ContestTurned(to=tuple(awake), contest=contest.id, faction=faction, words=words))


def fade(world: World) -> None:
    """Bring every lead a little nearer to nothing, once a day."""
    state = world.part(Contests)
    days, state.day = world.day - (state.day or world.day), world.day
    for contest in contests(world):
        lead = state.leads.get(contest.id, 0)
        if days > 0 and lead:
            less = min(abs(lead), contest.fades * days)
            _shift(world, contest, -less if lead > 0 else less)


# --- What comes of it -------------------------------------------------------------------------


class Holds(Condition):
    """A faction has what it was fighting over. It is the same for every player."""

    contest: ContestRef
    """Which contest."""
    faction: FactionRef
    """Which of its two factions."""

    def test(self, ctx: RuleContext) -> bool:
        return holder(ctx.world, self.contest) == self.faction


def lend(world: World, faction: str, number: str) -> float:
    """What a faction's members have from everything it is holding."""
    held = world.part(Contests).held
    return sum(
        side.lends.get(number, 0.0)
        for contest in (contests(world) if faction in held.values() else ())
        if held.get(contest.id) == faction
        for side in contest.sides
        if side.faction == faction
    )


def section(world: World, contest: Contest) -> Section:
    """How a contest stands, for a sheet."""
    lead = world.part(Contests).leads.get(contest.id, 0)
    has = holder(world, contest.id)
    names = [world.content.need(Faction, side.faction).name for side in contest.sides]
    ahead = names[0] if lead > 0 else names[1]
    words = f"{capital(ahead)}, by {abs(lead)} of {contest.needs}." if lead else "Nobody."
    rows = [Row("Ahead", (text(words),), abs(lead) / contest.needs)]
    for side, name in zip(contest.sides, names, strict=True):
        whose = f"{capital(name)} have it" if has == side.faction else f"If {name} had it"
        rows.append(Row(whose, (text(side.brings),)))
    return Section(capital(contest.name), tuple(rows), contest.summary)


def narrate(event: ContestTurned, view: View) -> Line:
    return view.line(event, event.words, "notice")
