"""Plants and what they do, as they are written."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Annotated

from pydantic import Field

from engine.api import Component, Definition, Entity, ItemRef, Ref, World, number

BREWING = "craft.brewing"

TraitRef = Annotated[str, Ref("trait")]


class Trait(Definition):
    """Something a plant, or a potion made from it, does."""

    name: str
    """Completes 'potion of ...'."""
    summary: str
    """What it does, with {n} for how much."""
    restores: dict[str, float] = Field(default_factory=dict)
    """Health, stamina or ember it gives back at once: {health: 30}."""
    lends: dict[str, float] = Field(default_factory=dict)
    """What it adds to the drinker's numbers for a while."""
    minutes: int = Field(default=60, ge=1, le=2000)
    """How long that lasts. Each is four seconds to the player."""
    harm: int = Field(default=0, ge=0, le=50)
    """Harm it does each second. Anything with this is a venom."""
    seconds: int = Field(default=6, ge=1, le=60)
    """How long the harm goes on."""
    worth: int = Field(default=10, ge=0)
    """What a bottle of it is worth."""


class Ingredient(Definition):
    """Something that can go into a still, and what it does."""

    item: ItemRef
    """What it is."""
    traits: tuple[TraitRef, ...] = Field(min_length=1, max_length=4)
    """What it does, by the ids of traits. Two things that share one can be brewed for it."""


@dataclass(slots=True)
class Tasted(Component):
    """What someone has found out about plants."""

    known: dict[str, list[str]] = field(default_factory=dict)


def ingredient(world: World, item: Entity) -> Ingredient | None:
    every = world.content.all(Ingredient).values()
    return next((i for i in every if i.item == item.proto), None)


def reading(trait: Trait, power: float) -> str:
    values = [*trait.restores.values(), *trait.lends.values(), trait.harm]
    return trait.summary.replace("{n}", f"{values[0] * power:.0f}")


def strength(world: World, who: Entity) -> float:
    """How strong whatever someone brews comes out. 1 is as its trait says."""
    return (60 + number(world, who, "brewing")) / 100


def venomous(traits: Iterable[Trait]) -> bool:
    """Whether more of these would harm someone than help them."""
    return sum(1 if trait.harm else -1 for trait in traits) > 0


def found_in(who: Entity, plant: Ingredient) -> list[str]:
    """What someone has found out about a plant."""
    tasted = who.get(Tasted)
    return tasted.known.get(plant.item, []) if tasted else []
