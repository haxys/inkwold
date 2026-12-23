"""What a lasting group keeps together: money and things, and a list of who moved what."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from engine.play.mail.box import send_letter
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.play.groups.roll import Group

NOTED = 60
"""How many entries the list goes back."""


def place_of(id: str) -> str:
    """The place that a group's things are kept in, by the id of the group."""
    return f"bank/{id}"


def kept(world: World, id: str) -> list[Entity]:
    """The things in a group's bank, the longest there first."""
    return world.items(place_of(id))


def alike(items: Iterable[Entity]) -> dict[tuple[str, str], list[Entity]]:
    """Things put together with others of the same kind that go by the same name."""
    found: dict[tuple[str, str], list[Entity]] = {}
    for item in items:
        found.setdefault((item.proto or "", item.name), []).append(item)
    return found


def note(world: World, group: Group, who: Entity, did: str) -> None:
    """Write down what someone did, for the others to read."""
    group.log.append(f"Day {world.day}, {world.clock}: {world.name(who)} {did}.")
    del group.log[:-NOTED]


def hand_back(world: World, id: str, group: Group, to: Entity | None) -> None:
    """Empty the bank of a group that is over, into the post of whoever was left to see to it."""
    things, amount = kept(world, id), group.money
    group.money = 0
    if to and (things or amount):
        words = f"This is what {group.title} had in its bank."
        send_letter(world, to, group.title, words, things, amount)
        return
    for item in things:
        world.destroy(item)
