"""Skills and perks, as they are written, and what someone has learned of them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Annotated

from pydantic import Field

from engine.api import Component, ContentSet, Definition, Entity, Fault, Ref

START = 10
"""How good everyone is at everything to begin with."""
BEST = 100
"""As good as it is possible to be."""
GOOD = 40
"""As good as anyone gets at something without devoting themselves to it."""
DEVOTIONS = 3
"""How many skills someone can devote themselves to."""

SkillRef = Annotated[str, Ref("skill")]
PerkRef = Annotated[str, Ref("perk")]
SpellRef = Annotated[str, Ref("spell")]


class Skill(Definition):
    """Something people get better at by doing it."""

    name: str
    """What players see it called."""
    path: str
    """The heading it is listed under."""
    summary: str
    """What it is good for, in a sentence."""
    grows: str
    """How to get better at it. Completes 'It grows ...'."""
    each: dict[str, float] = Field(default_factory=dict)
    """What every point of it above 10 adds to someone's numbers."""
    order: int = 50
    """Where it comes in lists."""


class Perk(Definition):
    """Something people can learn once a skill is good enough, for a point."""

    name: str
    """What players see it called."""
    skill: SkillRef
    """The skill it belongs to."""
    at: int = Field(ge=1, le=100)
    """How good the skill must be."""
    after: PerkRef | None = None
    """The perk to have first, if any."""
    instead_of: PerkRef | None = None
    """A perk that nobody can have as well as this one. That one should name this one too."""
    summary: str
    """What it does, in a sentence."""
    lends: dict[str, float] = Field(default_factory=dict)
    """What it adds to someone's numbers for good."""
    teaches: tuple[SpellRef, ...] = ()
    """Spells that come with it."""

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        other = content.find(Perk, self.instead_of)
        if other and other.instead_of != self.id:
            yield ("instead_of",), f"{other.id} should say that it is instead of {self.id}"


@dataclass(slots=True)
class Learned(Component):
    """What someone has learned."""

    skills: dict[str, int] = field(default_factory=dict)
    practice: dict[str, float] = field(default_factory=dict)
    """How far each is towards its next point."""
    rises: int = 0
    """How many points their skills have gained by use."""
    points: int = 0
    """Perks they may still choose."""
    growths: int = 0
    """Times they may still make a gauge longer."""
    grown: dict[str, int] = field(default_factory=dict)
    """How often each gauge has been chosen."""
    perks: list[str] = field(default_factory=list)
    spells: list[str] = field(default_factory=list)
    """Spells learned some other way than by a perk."""
    devoted: list[str] = field(default_factory=list)
    """The skills they can be great at, and not only good."""
    peaks: dict[str, int] = field(default_factory=dict)
    """How good they were at each skill they turned away from. Getting back there earns no level."""


def skill_of(who: Entity, skill: str) -> int:
    """How good someone is at a skill."""
    learned = who.get(Learned)
    return learned.skills.get(skill, START) if learned else START


def ceiling(who: Entity, skill: str) -> int:
    """How good someone can get at a skill by using it."""
    learned = who.get(Learned)
    return BEST if learned and skill in learned.devoted else GOOD


def has_perk(who: Entity, perk: str) -> bool:
    learned = who.get(Learned)
    return learned is not None and perk in learned.perks
