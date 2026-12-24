"""The rack at the gatehouse, which has plain arms for anyone who comes without."""

from __future__ import annotations

import pytest

from engine.api import Unique
from tests.cairn import begin, put
from tests.support import Typist, join

GEAR = ("hold.sword", "hold.shield", "hold.coat")
GATE = "room/hold.gatehouse"


@pytest.fixture
def ada() -> Typist:
    return begin()


def count(who: Typist, place: str, *kinds: str) -> int:
    return sum(i.proto in (kinds or GEAR) for i in who.simulation.world.items(place))


def everywhere(who: Typist) -> int:
    return sum(i.proto in GEAR for i in who.simulation.world.of_kind("item"))


def test_everyone_gets_one_of_each_and_no_more(ada: Typist) -> None:
    ada.type("take all")
    assert count(ada, ada.id) == 3
    assert "You have a plain sword already." in ada.type("take sword")
    assert "already" in ada.type("take all")
    assert count(ada, ada.id) == 3
    bram = join(ada.simulation, "Bram")
    bram.type("take sword", "take shield", "take coat")
    assert count(bram, bram.id) == 3
    assert count(ada, GATE) == 3


def test_take_all_brings_what_is_missing(ada: Typist) -> None:
    ada.type("take sword")
    assert "already" not in ada.type("take all")
    assert count(ada, ada.id) == 3


def test_what_is_put_down_at_the_gate_goes_back_on_the_rack(ada: Typist) -> None:
    ada.type("take all")
    said = ada.type("drop all")
    assert said.count("Ide") == 1
    assert "back on the rack" in said
    assert (count(ada, ada.id), count(ada, GATE)) == (0, 3)
    ada.type("take all")
    assert count(ada, ada.id) == 3


def test_a_lost_sword_is_replaced_and_the_old_one_is_gone(ada: Typist) -> None:
    for _ in range(3):
        ada.type("take sword")
        put(ada, "hold.square")
        ada.type("drop sword")
        put(ada, "hold.gatehouse")
    assert "brought back" in ada.type("take sword")
    assert count(ada, "room/hold.square") == 0
    assert everywhere(ada) == 4


def test_a_sword_somebody_else_has_is_left_with_them(ada: Typist) -> None:
    bram = join(ada.simulation, "Bram")
    ada.type("take sword", "give sword to Bram", "take sword")
    assert count(ada, ada.id) == count(bram, bram.id) == 1


def test_a_sword_that_was_made_special_is_never_tidied_away(ada: Typist) -> None:
    ada.type("take sword")
    (sword,) = ada.simulation.world.items(ada.id)
    sword.put(Unique(lends={"power": 3}, note="It is warm."))
    ada.type("drop sword")
    ada.wait(30)
    assert ada.simulation.world.get(sword.id) is sword
    ada.type("take sword")
    ada.type(f"take #{sword.id}")
    assert sword.place == ada.id


def test_piles_left_from_before_are_cleared(ada: Typist) -> None:
    world = ada.simulation.world
    for kind in GEAR * 3:
        world.spawn(kind, GATE)
    ada.wait(10)
    assert count(ada, GATE) == 3


def test_nobody_pays_for_the_free_gear(ada: Typist) -> None:
    ada.type("take all")
    put(ada, "hold.smithy")
    for thing in ("sword", "shield", "coat"):
        ada.type(f"sell {thing}", f"unmake {thing}")
    assert count(ada, ada.id) == 3


def test_a_shop_buys_as_many_as_are_offered(ada: Typist) -> None:
    world = ada.simulation.world
    for _ in range(3):
        world.spawn("craft.iron_bar", ada.id)
    put(ada, "hold.smithy")
    ada.wait(5)
    assert "2 iron bars" in ada.type("sell 2 iron bars")
    assert count(ada, ada.id, "craft.iron_bar") == 1
