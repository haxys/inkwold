"""What has been done to an item since it was only its kind, and what that makes it worth."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import Field

from engine.api import (
    Component,
    Definition,
    Entity,
    Game,
    ItemRef,
    Unique,
    World,
    capital,
    lent_by,
    listing,
)


@dataclass(frozen=True, slots=True)
class Grade:
    """How well something came out."""

    word: str
    factor: float
    """What it does to everything the thing is good for."""
    worth: float
    above: float
    """How far past the recipe someone's skill must be."""


GRADES = (
    Grade("rough", 0.85, 0.7, -99),
    Grade("", 1.0, 1.0, -3),
    Grade("fine", 1.15, 1.4, 10),
    Grade("superb", 1.3, 1.9, 22),
    Grade("masterly", 1.5, 2.6, 36),
)
PLAIN = 1
LUCK = 6
CRAFT = 2
"""How much more a binding adds to a thing than the Ember in it costs."""
LABELS = {
    "power": "weapon",
    "ember": "Ember",
    "health": "Health",
    "stamina": "Stamina",
    "spell_power": "spells",
    "thrift": "thrift",
}
"""What a number is called on an item, where the word itself would not do."""


@dataclass(slots=True)
class Made(Component):
    """What has been done to one item since it was only its kind."""

    grade: int = PLAIN
    honed: float = 0
    """How much better honing has made it, out of 100."""
    maker: str = ""
    bound: dict[str, float] = field(default_factory=dict)
    """What is bound into it, and how strongly."""


class Boon(Definition):
    """Something that can be bound into a thing."""

    name: str
    """Completes 'iron sword of ...'."""
    summary: str
    """What it does, with {n} for how much: 'It burns whatever it hits for {n} more.'"""
    lends: dict[str, float]
    """What it adds to its wearer's numbers at full strength."""
    into: tuple[str, ...]
    """Where the things it can be bound into are worn or held."""
    worth: int = Field(default=40, ge=0)
    """What it adds to a thing's worth, at full strength."""
    found_on: tuple[ItemRef, ...] = ()
    """Kinds of item that already have it in them. Unmaking one teaches it."""


def reading(boon: Boon, strength: float) -> str:
    """What a boon does at some strength, in words."""
    by = next(iter(boon.lends.values()), 0) * strength
    return boon.summary.replace("{n}", f"{by:.1f}".removesuffix(".0"))


# --- What an item is worth and does -----------------------------------------------------------


def refresh(world: World, item: Entity) -> None:
    """Work out an item's name, numbers and worth again from what has been done to it."""
    made, kind = item.need(Made), world.item(item)
    if kind is None:
        return
    grade = GRADES[made.grade]
    factor = grade.factor * (1 + made.honed / 100)
    lends = {n: round(by * (factor - 1), 1) for n, by in kind.lends.items() if by > 0}
    worth = kind.worth * grade.worth * (1 + made.honed / 100)
    notes = [f"{made.maker} made it."] if made.maker else []
    notes += ["It has been honed."] if made.honed else []
    names = []
    for ref, strength in made.bound.items():
        boon = world.content.find(Boon, ref)
        if boon is None:
            continue
        for name, by in boon.lends.items():
            lends[name] = round(lends.get(name, 0) + by * strength, 1)
        worth += boon.worth * strength * CRAFT
        names.append(boon.name)
        notes.append(reading(boon, strength))
    called = f"{grade.word} {kind.name}".strip()
    item.name = f"{called} of {listing(names)}" if names else called
    item.put(
        Unique({n: by for n, by in lends.items() if by}, " ".join(notes), round(worth) - kind.worth)
    )


def stats(world: World, item: Entity) -> str:
    """What wearing something does for its wearer, such as 'weapon 12, armour 3'."""
    return stats_of(lent_by(world, item))


def stats_of(lends: dict[str, float]) -> str:
    """The same for a kind of thing, from what it lends."""
    parts = []
    for name, by in lends.items():
        label = LABELS.get(name, name.replace("_", " "))
        parts.append(f"{label} {by:.0f}" if abs(by) >= 1 else f"{label} {by:.1f}")
    return ", ".join(parts)


def _look(world: World, viewer: Entity, thing: Entity) -> str:
    if thing.kind != "item":
        return ""
    words = stats(world, thing)
    return f"{capital(words)}." if words else ""


def install(game: Game) -> None:
    game.add_component("made", Made)
    game.add_describer(_look)
