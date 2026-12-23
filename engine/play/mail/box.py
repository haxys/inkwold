"""Where letters wait, and what comes with them, until whoever they are for has read them."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from engine.text import Line, link, text
from engine.world.entity import Component, Entity
from engine.world.names import player_id
from engine.world.world import World

MOST = 40
"""How many letters someone's box holds. Ones the game sends always fit."""


@dataclass(slots=True)
class Letter:
    """Something written to a player, perhaps with things in it."""

    sender: str
    """Who it says it is from."""
    words: str
    tick: int
    """When it was sent."""
    inside: str = ""
    """The id of the place its contents are kept in, if it came with any."""
    money: int = 0
    read: bool = False


@dataclass(slots=True)
class Mailbox(Component):
    """The letters a player has, oldest first."""

    letters: list[Letter] = field(default_factory=list)
    received: int = 0
    """How many there have ever been."""


def letters_of(who: Entity) -> list[Letter]:
    """The letters in someone's box, oldest first."""
    box = who.get(Mailbox)
    return box.letters if box else []


def contents(world: World, letter: Letter) -> list[Entity]:
    """The things in a parcel that have yet to be collected."""
    return world.items(letter.inside) if letter.inside else []


def holds_anything(world: World, letter: Letter) -> bool:
    return bool(letter.money or contents(world, letter))


def send_letter(
    world: World,
    to: Entity,
    sender: str,
    words: str,
    items: Iterable[Entity] = (),
    money: int = 0,
) -> Letter:
    """Put a letter in a player's box, with anything that goes with it. They are told if awake.

    The things are moved. Money is not taken from anyone: do that first.
    """
    box, items = to.need(Mailbox), list(items)
    box.received += 1
    letter = Letter(sender, words, world.tick, money=money)
    if items:
        letter.inside = f"mail/{player_id(world.name(to))}/{box.received}"
        for item in items:
            world.move(item, letter.inside)
    box.letters.append(letter)
    kind = "a parcel" if items or money else "a letter"
    world.show(
        to,
        Line(
            "mail",
            [
                text(f"There is {kind} for you from {sender}. "),
                link("Read it", f"mail read {len(box.letters)}"),
            ],
            "notice",
        ),
    )
    return letter
