"""What makes a creature dangerous: how much it can take, and how it attacks."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from pydantic import Field

from engine.api import ContentSet, Definition, Entity, Fault, ItemRef, NpcRef, Part, Ref, World

BlowRef = Annotated[str, Ref("blow")]


class Blow(Definition):
    """One way a creature attacks: how it looks coming, and what stops it."""

    name: str
    """What it is called once it has landed: 'lunge'."""
    tell: str
    """What it is seen doing first. Completes 'The wolf ...'."""
    hit: str
    """The verb for landing it, as 'you' would do it: 'slam into'."""
    force: int = Field(ge=1, le=200)
    """How much harm it does before armour."""
    ready: int = Field(default=6, ge=2, le=20)
    """Seconds from the first sign of it to when it lands. People need time to read."""
    block: bool = True
    """Whether a raised guard stops it."""
    shove: bool = False
    """Whether a shove puts them off it."""
    shoves: int = Field(default=1, ge=1, le=6)
    """How many people have to shove it, within the warning, to put them off it."""
    wide: bool = False
    """Whether it lands on everyone who is fighting it, and not only on one of them."""
    holds: int = Field(default=0, ge=0, le=60)
    """Seconds that it keeps hold of whoever it lands on, unless a friend gets them loose."""
    crush: int = Field(default=0, ge=0, le=50)
    """Harm it does each second to whoever it is holding. Armour is no help."""
    ember: bool = False
    """Whether it burns, so that warmth and not armour is what helps."""
    venom: int = Field(default=0, ge=0, le=50)
    """Harm it goes on doing each second, for six seconds, once it has landed."""

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        if self.crush and not self.holds:
            yield ("crush",), "it only crushes somebody it holds, so it needs 'holds' too"
        if self.shoves > 1 and not self.shove:
            yield ("shoves",), "no number of people can shove it unless it has 'shove: true'"


class Spoil(Part):
    """Something to be had from a creature once it is dead."""

    item: ItemRef
    chance: int = Field(default=100, ge=1, le=100)
    """How often there is any, out of 100."""


class Foe(Definition):
    """What makes a kind of creature dangerous. Anyone without one can't be fought."""

    npc: NpcRef
    """Which kind of creature. It needs 'many: true'."""
    health: int = Field(ge=1, le=20000)
    """How much harm it can take."""
    armour: int = Field(default=0, ge=0, le=200)
    """How tough its hide is. 30 halves a blow."""
    burns: float = Field(default=1, ge=0, le=5)
    """How much harm fire does it: 1 is the usual, 2 is twice that, 0 is none."""
    blows: tuple[BlowRef, ...] = Field(min_length=1)
    """The ways it attacks. It picks one each time, so list one twice to see it more."""
    pause: int = Field(default=6, ge=1, le=60)
    """Seconds it takes to gather itself after each."""
    wary: int | None = Field(
        default=None,
        ge=1,
        le=600,
        description="Seconds it watches someone before it attacks. Empty if it only fights back.",
    )
    people: int = Field(default=1, ge=1, le=8)
    """How many people it takes. If it is more than one, looking at it says so."""
    notices: str = "looks up, and sees you"
    """What it does on first seeing someone. Completes 'The wolf ...'."""
    spoils: tuple[Spoil, ...] = ()
    """What everyone who helped to bring it down gets."""


def foe_of(world: World, who: Entity | None) -> Foe | None:
    """What makes a creature dangerous, or None for everyone else."""
    kinds: dict[str, Foe] = world.content.cached(
        "foes", lambda content: {foe.npc: foe for foe in content.all(Foe).values()}
    )
    return kinds.get(who.proto or "") if who and who.kind == "npc" else None
