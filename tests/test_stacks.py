"""Several of the same thing: taking, dropping and giving some of them, and their buttons."""

from __future__ import annotations

from typing import Any

import pytest

from engine.play.projection import view
from engine.world.components import Unique
from tests.support import Typist, join, start


@pytest.fixture
def ada() -> Typist:
    return join(start())


def pebbles(who: Typist, place: str = "") -> int:
    items = who.simulation.world.items(place or who.id)
    return sum(item.proto == "yard.pebble" for item in items)


def actions(who: Typist, where: str, name: str) -> dict[str, dict[str, str]]:
    """The buttons on a card, by label."""
    shown = view(who.simulation.world, who.entity)[where]
    cards: list[dict[str, Any]] = shown["items"] if where == "inventory" else shown
    found = next(card for card in cards if card["name"] == name)
    return {action["label"]: action for action in found["actions"]}


def laden(who: Typist, count: int) -> Typist:
    for _ in range(count):
        who.simulation.world.spawn("yard.pebble", who.id)
    return who


def test_a_number_takes_and_drops_that_many(ada: Typist) -> None:
    assert ada.type("take 2 pebbles").count("You take the pebble.") == 2
    laden(ada, 2)
    assert ada.type("drop 3 pebbles").count("You set the pebble down.") == 3
    assert pebbles(ada) == 1
    assert pebbles(ada, "room/yard.gate") == 3


def test_a_number_there_are_not_enough_for_moves_nothing(ada: Typist) -> None:
    assert "There are 2 to choose from." in ada.type("take 3 pebbles")
    assert "There are 2 to choose from." in ada.type("take 0 pebbles")
    laden(ada, 1)
    assert "There is only one." in ada.type("drop 4 pebbles")
    assert pebbles(ada) == 1


def test_a_number_goes_into_and_out_of_a_container(ada: Typist) -> None:
    laden(ada, 3).type("north")
    ada.type("put 2 pebbles in crate")
    assert pebbles(ada) == 1
    ada.type("drop pebble", "take 2 pebbles from crate")
    assert pebbles(ada) == 2
    assert pebbles(ada, "room/yard.shed") == 1


def test_a_number_can_be_given() -> None:
    ada = laden(join(start()), 3)
    bram = join(ada.simulation, "Bram")
    ada.type("give 2 pebbles to Bram")
    assert (pebbles(ada), pebbles(bram)) == (1, 2)


def test_a_stack_offers_one_or_all_and_does_what_it_says(ada: Typist) -> None:
    laden(ada, 4)
    offered = actions(ada, "inventory", "4 pebbles")
    assert "Drop" not in offered
    assert offered["Drop one"]["says"] == "Drop one pebble"
    assert offered["Drop all"]["says"] == "Drop all 4 pebbles"
    ada.type(offered["Drop one"]["cmd"])
    assert pebbles(ada) == 3
    ada.type(actions(ada, "inventory", "3 pebbles")["Drop all"]["cmd"])
    assert pebbles(ada) == 0
    lying = actions(ada, "items", "6 pebbles")
    ada.type(lying["Take one"]["cmd"])
    assert pebbles(ada) == 1
    ada.type(actions(ada, "items", "5 pebbles")["Take all"]["cmd"])
    assert pebbles(ada) == 6


def test_one_thing_is_simply_dropped(ada: Typist) -> None:
    laden(ada, 1)
    assert actions(ada, "inventory", "pebble")["Drop"]["says"] == "Drop pebble"


def test_drop_all_on_a_stack_leaves_the_one_that_is_special(ada: Typist) -> None:
    laden(ada, 3)
    special = ada.simulation.world.items(ada.id)[0]
    special.put(Unique(note="It hums."))
    ada.type(actions(ada, "inventory", "2 pebbles")["Drop all"]["cmd"])
    assert ada.simulation.world.items(ada.id) == [special]
