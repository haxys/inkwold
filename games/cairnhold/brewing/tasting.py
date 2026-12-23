"""Finding out what plants do."""

from __future__ import annotations

from engine.api import (
    Entity,
    Item,
    Refused,
    Row,
    Section,
    Turn,
    World,
    command,
    listing,
    number,
    show_sheet,
    text,
)
from games.cairnhold.afflictions import poison
from games.cairnhold.brewing.definitions import (
    BREWING,
    Ingredient,
    Tasted,
    Trait,
    found_in,
    ingredient,
    reading,
    strength,
)
from games.cairnhold.skills.growing import practise


def learn_trait(who: Entity, item: str, trait: str) -> bool:
    """Note something about a plant. Returns whether it was news."""
    known = who.need(Tasted).known.setdefault(item, [])
    if trait in known:
        return False
    known.append(trait)
    return True


@command(
    "taste",
    "{item:held}",
    help="Eat a little of a plant to find out something it does.",
    verbs=["chew", "nibble", "eat"],
    group="Making",
    details="It uses the plant up. Each taste tells you one more thing. “Plants” lists what you "
    "have found out.",
)
def taste(turn: Turn) -> None:
    world, player, item = turn.world, turn.player, turn.entity("item")
    found = ingredient(world, item)
    if found is None:
        raise Refused(f"You would only break a tooth on the {world.name(item)}.")
    known = found_in(player, found)
    unknown = [trait for trait in found.traits if trait not in known]
    if not unknown:
        raise Refused(f"You know all there is to know about {world.name(item)}.")
    learned = unknown if number(world, player, "keen_tongue") else unknown[:1]
    name = world.name(item)
    world.destroy(item)
    for ref in learned:
        learn_trait(player, found.item, ref)
        trait = world.content.need(Trait, ref)
        turn.tell(f"You taste {trait.name} in the {name}.", "notice")
        if trait.harm:
            poison(world, player, player, 1, 4)
    practise(world, player, BREWING, 3 * len(learned))


@command(
    "plants",
    help="See what you have found out about what grows here.",
    verbs=["herbs", "ingredients"],
    group="Making",
)
def plants(turn: Turn) -> None:
    world, player = turn.world, turn.player
    tasted = [plant for plant in world.content.all(Ingredient).values() if found_in(player, plant)]
    rows = tuple(_plant_row(world, player, plant) for plant in tasted)
    sections = [Section("Plants", rows, "" if rows else "Nothing yet. Taste something.")]
    known, power = player.need(Tasted).known.values(), strength(world, player)
    traits = {trait for each in known for trait in each}
    what = [
        Row(trait.name.capitalize(), (text(reading(trait, power)),))
        for ref, trait in world.content.all(Trait).items()
        if ref in traits
    ]
    if what:
        sections.append(Section("What you could brew for", tuple(what)))
    show_sheet(world, player, "Plants", sections, "plants")


def _plant_row(world: World, who: Entity, plant: Ingredient) -> Row:
    names = [world.content.need(Trait, trait).name for trait in found_in(who, plant)]
    left = len(plant.traits) - len(names)
    more = f", and {left} more to find" if left else ""
    return Row(called(world, plant.item).capitalize(), (text(listing(names) + more),))


def called(world: World, ref: str) -> str:
    return world.content.need(Item, ref).name
