"""Mixing plants that agree."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from itertools import product

from engine.api import Entity, Refused, Turn, World, command, number
from games.cairnhold.brewing.bottles import bottle
from games.cairnhold.brewing.definitions import (
    BREWING,
    Ingredient,
    Trait,
    ingredient,
    strength,
    venomous,
)
from games.cairnhold.brewing.tasting import called, learn_trait
from games.cairnhold.making import Crafted, need_station
from games.cairnhold.skills.growing import practise


@command(
    "brew",
    "{a:held} with|and {b:held}",
    "{a:held} with|and {b:held} and {c:held}",
    help="Mix two or three plants at a still.",
    verbs=["mix", "distil", "concoct"],
    group="Making",
    details="You get whatever at least two of them have in common. A third that shares it too "
    "makes it stronger. If they share nothing, they are wasted.",
)
def brew(turn: Turn) -> None:
    world, player = turn.world, turn.player
    need_station(world, player, "still")
    items = [turn.entity(slot) for slot in ("a", "b", "c") if turn.has(slot)]
    plants = _plants(world, items)
    counts = Counter(trait for plant in plants for trait in plant.traits)
    shared = {trait: count for trait, count in counts.items() if count > 1}
    for item in items:
        world.destroy(item)
    _take_note(turn, plants, shared)
    if shared:
        _bottle(turn, shared)
        return
    practise(world, player, BREWING, 1)
    turn.tell("It goes grey and settles into mud. Those two have nothing to say to each other.")


def _plants(world: World, items: list[Entity]) -> list[Ingredient]:
    """What someone wants to mix, if it is all different and all fit for a still."""
    plants = []
    for item in items:
        plant = ingredient(world, item)
        if plant is None:
            raise Refused(f"The {world.name(item)} wouldn't do a brew any good.")
        plants.append(plant)
    if len({plant.item for plant in plants}) < len(plants):
        raise Refused("It takes different things. One plant only makes tea.")
    return plants


def _take_note(turn: Turn, plants: list[Ingredient], shared: Iterable[str]) -> None:
    """What plants turn out to share is something learned about each of them."""
    for plant, trait in product(plants, shared):
        if trait in plant.traits and learn_trait(turn.player, plant.item, trait):
            name = turn.world.content.need(Trait, trait).name
            turn.tell(f"There is {name} in {called(turn.world, plant.item)}, then.", "quiet")


def _bottle(turn: Turn, shared: dict[str, int]) -> None:
    world, player = turn.world, turn.player
    traits = {ref: world.content.need(Trait, ref) for ref in shared}
    venom = venomous(traits.values())
    if number(world, player, "clear_draught"):
        shared = {ref: n for ref, n in shared.items() if bool(traits[ref].harm) == venom}
    power = strength(world, player)
    strengths = {ref: round(power * (1.25 if n > 2 else 1), 2) for ref, n in shared.items()}
    count = 1 + int(number(world, player, "bottles"))
    made = [bottle(world, strengths, player.id) for _ in range(count)]
    world.emit(
        Crafted(
            actor=player.id,
            place=player.place,
            item=made[0].id,
            proto=made[0].proto or "",
        )
    )
    if count > 1:
        turn.tell("There is enough for a second.", "quiet")
    worth = sum(t.worth for t in traits.values())
    practise(world, player, BREWING, 4 + worth / 6)
