"""How much characters carry, and how much more they could."""

from __future__ import annotations

from collections.abc import Sequence

from engine.content.definitions import Item
from engine.play.numbers import number
from engine.play.parsing.commands import Refused
from engine.world.components import Unique
from engine.world.entity import Entity
from engine.world.world import World


def carried(world: World, actor: Entity, item: str) -> list[Entity]:
    """Everything of one kind that someone has on them, bags included.

    The plainest come first, so that what is worn or one of a kind is the last to be used up.
    """
    held = sorted(world.items(actor.id), key=lambda e: (world.is_worn(e), e.has(Unique)))
    found = [e for e in held if e.proto == item]
    for each in held:
        found += carried(world, each, item)
    return found


def stands_apart(world: World, item: Entity) -> bool:
    """Whether something isn't just another of its kind: worn, filled, or altered."""
    return world.is_worn(item) or bool(world.items(item.id)) or item.has(Unique)


def so_many(world: World, like: Entity, among: Sequence[Entity], number: int) -> list[Entity]:
    """As many of one kind as somebody asked for. The plainest go first.

    If there aren't that many they are told so, and the command stops there.
    """
    same = [each for each in among if (each.proto, each.name) == (like.proto, like.name)]
    if not 1 <= number <= len(same):
        there = f"There are {len(same)} to choose from." if len(same) > 1 else "There is only one."
        raise Refused(there)
    return sorted(same, key=lambda each: stands_apart(world, each))[:number]


def load_of(world: World, carrier: Entity) -> int:
    """The bulk of everything a character carries, including inside containers."""
    return sum(bulk_of(world, item) for item in world.items(carrier.id))


def measured(world: World, amount: int | str) -> str:
    """An amount carried, in whatever unit the game counts in: *3 lb*."""
    return f"{amount} {world.game.settings.capacity_unit}".strip()


def bulk_of(world: World, item: Entity) -> int:
    """What picking something up would add, with whatever is inside it."""
    definition = world.item(item)
    return (definition.bulk if definition else 0) + load_of(world, item)


def strength_of(world: World, carrier: Entity) -> int:
    """How much a character can carry in their hands and pockets, before any bag."""
    return int(number(world, carrier, "capacity", world.game.settings.capacity))


def capacity_of(world: World, carrier: Entity, without: Entity | None = None) -> int:
    """The most a character can carry, given the best bag they have in hand."""
    held = (world.item(item) for item in world.items(carrier.id) if item is not without)
    return strength_of(world, carrier) + max((d.capacity for d in held if d), default=0)


def could_hold(world: World, carrier: Entity, kind: Item, inside: int = 0) -> bool:
    """Whether someone could carry one more thing of a kind. A bag makes room for itself."""
    most = max(capacity_of(world, carrier), strength_of(world, carrier) + kind.capacity)
    return load_of(world, carrier) + kind.bulk + inside <= most


def room_for(world: World, carrier: Entity, item: Entity) -> bool:
    """Whether someone could carry this as well."""
    kind = world.item(item)
    return kind is None or could_hold(world, carrier, kind, load_of(world, item))


def has_on_them(world: World, carrier: Entity, item: Entity) -> bool:
    """Whether someone is carrying something, in a bag or not."""
    holder = world.get(item.place or "")
    while holder and holder is not carrier:
        holder = world.get(holder.place or "")
    return holder is carrier


def leaning_on(world: World, carrier: Entity, item: Entity, kept: bool = False) -> str | None:
    """Why a bag can't be parted with yet, if the rest is too much to carry without it.

    ``kept`` is for something put inside another thing they carry, which lightens nothing.
    """
    left = load_of(world, carrier) - (0 if kept else bulk_of(world, item))
    kind = world.item(item)
    if not kind or not kind.capacity or left <= capacity_of(world, carrier, without=item):
        return None
    return f"You couldn't carry the rest without the {world.name(item)}. Put something down first."


def too_much(world: World, carrier: Entity, item: Entity) -> str:
    most, extra = capacity_of(world, carrier), bulk_of(world, item)
    if extra > most:
        name = world.name(item)
        return f"The {name} is {measured(world, extra)}. The most you can carry is {most}."
    if not world.game.settings.capacity_unit:
        return "Your hands and pockets are full. Put something down first."
    spare = measured(world, most - load_of(world, carrier))
    return (
        f"Your hands and pockets are full. This is {measured(world, extra)}, and you have room "
        f"for {spare}. Put something down first."
    )
