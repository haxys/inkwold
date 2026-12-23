"""What a faction is, as builders write one."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import pairwise
from typing import Annotated

from pydantic import Field

from engine.content.contentset import ContentSet
from engine.content.problems import Fault
from engine.content.types import ContentType, Definition, Part, Ref

FactionRef = Annotated[str, Ref("faction")]


class Rank(Part):
    """How far someone can rise in a faction."""

    name: str
    """What someone of this rank is called: 'Kindler'."""
    at: int = Field(ge=0, le=1000)
    """The standing that earns it. The first rank should be 0."""
    says: str = ""
    """What it brings, in a sentence."""
    lends: dict[str, float] = Field(default_factory=dict)
    """What it adds to a member's numbers. Only their own rank counts, and not those below it."""


class Faction(Definition):
    """People with a purpose, who remember what a player has done for them, or to them."""

    name: str
    """What it is called: 'the Harbour Watch'."""
    summary: str
    """What they want, in a sentence."""
    lead: str = ""
    """Where to find them, for someone who isn't one of them."""
    ranks: tuple[Rank, ...] = Field(min_length=1)
    """The lowest first."""
    rivals: dict[FactionRef, Annotated[int, Field(ge=1, le=100)]] = Field(
        default_factory=dict,
        description="Factions that think worse of someone for helping this one, and by what "
        "percent of the help.",
    )
    order: int = 50
    """Where it comes in lists."""

    def faults(self) -> Iterator[Fault]:
        if self.ranks[0].at:
            yield ("ranks", 0, "at"), "the first rank is for whoever has just joined, so it is at 0"
        for index, (lower, upper) in enumerate(pairwise(self.ranks), 1):
            if upper.at <= lower.at:
                yield ("ranks", index, "at"), "each rank needs more standing than the one before"

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        if self.id in self.rivals:
            yield ("rivals",), "a faction can't be its own rival"


FACTION = ContentType(
    "faction",
    Faction,
    "factions.yaml",
    "People with a purpose, whom a player can please, cross and join.",
    "name: the Gardeners\nsummary: They want everything to grow.\n"
    "ranks: [{name: Weeder, at: 0}, {name: Pruner, at: 100}]\n",
)
