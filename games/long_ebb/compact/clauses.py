"""What the town has agreed, and what it could."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import Field

from engine.api import (
    Component,
    Condition,
    Conditions,
    Definition,
    Effects,
    NpcRef,
    Part,
    Ref,
    RuleContext,
    World,
    run,
)
from games.long_ebb.deeds import DeedRef

ClauseRef = Annotated[str, Ref("clause")]


class Bar(Part):
    """Something the clause makes impossible."""

    action: Literal["move", "take", "give"]
    """What is prevented."""
    when: Conditions = Field(description="'at' tests the room being left.")
    say: str
    """What the person is told."""


class Breach(Part):
    """Something the clause forbids but cannot stop."""

    on: str = Field(description="An event, such as 'taken' or 'moved'.")
    when: Conditions = ()
    deed: DeedRef
    """What they are then known to have done."""


class Sway(Part):
    """A belief that moves votes."""

    act: DeedRef
    """What the voter believes was done."""
    about: NpcRef | None = Field(default=None, description="Leave out for anyone at all.")
    weight: int = Field(ge=-100, le=100)
    """How far believing it moves them. Below 0 is against."""


class Clause(Definition):
    """A rule the town can adopt."""

    title: str
    """What the clause says, as it is read out."""
    text: str = Field(description="'{number}' becomes the number that was agreed.")
    measure: Literal["", "cap", "levy", "ration", "hush"] = Field(
        default="", description="What trade or talk should enforce, using the number."
    )
    low: int = 0
    """The least it can be set to, for a clause with a number in it."""
    usual: int = 0
    """The number suggested."""
    high: int = 0
    """The most it can be set to."""
    interests: dict[str, int] = Field(
        default_factory=dict, description="How each trait leans, -100 to 100."
    )
    steeper: dict[str, int] = Field(
        default_factory=dict, description="How a trait's lean changes per step above usual."
    )
    voices: dict[NpcRef, int] = Field(default_factory=dict, description="Particular people.")
    sways: tuple[Sway, ...] = ()
    """Beliefs that move people for or against it."""
    bars: tuple[Bar, ...] = ()
    """Things nobody may do at all while it stands."""
    breaches: tuple[Breach, ...] = ()
    """Things people are talked about for doing while it stands."""
    replaces: tuple[ClauseRef, ...] = ()
    """Clauses struck out when this one passes."""
    needs: Conditions = Field(default=(), description="What it takes to propose it.")
    unready: str = Field(default="", description="Said when 'needs' do not hold.")
    passed: Effects = ()
    """What happens when it is carried."""
    repealed: Effects = ()
    """What happens when it is struck out."""
    standing: bool = Field(default=False, description="In force when the world begins.")


@dataclass(slots=True)
class Law:
    number: int
    by: str
    tick: int


@dataclass(slots=True)
class Proposal:
    clause: str
    number: int
    by: str
    repeal: bool
    closes: int
    second: str = ""
    votes: dict[str, bool] = field(default_factory=dict)


@dataclass(slots=True)
class Compact(Component):
    """What is in force, what is being argued over, and who has broken what."""

    laws: dict[str, Law] = field(default_factory=dict)
    proposal: Proposal | None = None
    seeded: list[str] = field(default_factory=list)
    breaches: dict[str, int] = field(default_factory=dict)
    record: list[str] = field(default_factory=list)


def measure(world: World, name: str) -> int | None:
    """The number a kind of rule is set to, or None when no such rule is in force."""
    for ref, law in world.part(Compact).laws.items():
        clause = world.content.find(Clause, ref)
        if clause and clause.measure == name:
            return law.number
    return None


def in_force(world: World) -> Iterator[tuple[str, Clause, Law]]:
    for ref, law in world.part(Compact).laws.items():
        clause = world.content.find(Clause, ref)
        if clause:
            yield ref, clause, law


def wording(clause: Clause, number: int) -> str:
    return clause.text.replace("{number}", str(number))


def adopt(world: World, ref: str, number: int, by: str) -> None:
    clause = world.content.find(Clause, ref)
    if clause is None:
        return
    laws = world.part(Compact).laws
    for other in clause.replaces:
        if other in laws:
            strike_out(world, other, by)
    laws[ref] = Law(number, by, world.tick)
    run(clause.passed, world.context(world.get(by)))


def strike_out(world: World, ref: str, by: str) -> None:
    clause = world.content.find(Clause, ref)
    if world.part(Compact).laws.pop(ref, None) and clause:
        run(clause.repealed, world.context(world.get(by)))


class InForce(Condition):
    """A clause of the compact is in force."""

    clause: ClauseRef = Field(description="Which clause.")
    mine: bool = Field(default=False, description="Only if this player proposed it.")

    def test(self, ctx: RuleContext) -> bool:
        law = ctx.world.part(Compact).laws.get(self.clause)
        if law is None:
            return False
        return not self.mine or (ctx.actor is not None and law.by == ctx.actor.id)


def seed(world: World) -> None:
    """Bring clauses that stood before the players came into force, once."""
    state = world.part(Compact)
    for ref, clause in world.content.all(Clause).items():
        if clause.standing and ref not in state.seeded:
            state.seeded.append(ref)
            state.laws[ref] = Law(clause.usual, "", world.tick)
